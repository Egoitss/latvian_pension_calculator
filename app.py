import json
import os
import time
from datetime import date as _date

from dotenv import load_dotenv

load_dotenv()  # load DEEPSEEK_API_KEY / ANTHROPIC_API_KEY from .env

from flask import (
    Flask, jsonify, make_response, redirect,
    render_template, request, send_from_directory, url_for,
)
from data import (
    PLANS, VSAOI_CEILING, P2L_RATE, DEFAULT_RETURN,
    PENSION_TAX_FREE_THRESHOLD, PENSION_TAX_RATE,
    LATVIJA_LV_P2L_URL, MANAPENSIJA_STATS_URL, STATE_PENSION_URL,
    P3_PLANS, contribution_rates, STATUTES, DATA_UPDATED,
)
from calculator import (
    build_plan_schedule, should_apply_vsaoi_ceiling,
    calculate_projection,
)
import delivery
import jsonld
import langpath
import llms
import seo
import site_chrome
from money import format_eur
from i18n import (
    lang_from_path, make_t, js_catalog,
)
from report_pdf import build_report_pdf
import ai_budget
import ai_review
import download_counter
import rate_limit

app = Flask(__name__)

# Max PDF exports per IP per hour (each may trigger one AI call).
try:
    EXPORT_LIMIT = int(os.environ.get("EXPORT_RATE_LIMIT", "20"))
except ValueError:
    EXPORT_LIMIT = 20

# /api/recommend is a paid LLM call (Anthropic); throttle it like the
# PDF export — a per-IP hourly cap plus an independent daily budget.
try:
    REC_LIMIT = int(os.environ.get("RECOMMEND_RATE_LIMIT", "10"))
except ValueError:
    REC_LIMIT = 10
try:
    REC_DAILY_LIMIT = int(os.environ.get("RECOMMEND_DAILY_LIMIT", "200"))
except ValueError:
    REC_DAILY_LIMIT = 200
REC_BUDGET_FILE = os.environ.get(
    "RECOMMEND_BUDGET_FILE",
    os.path.join(os.path.dirname(__file__), "rec_budget.json"),
)

# Defense-in-depth headers on every response. Every script is a
# same-origin file: Tailwind is compiled at build time, Chart.js and
# GoatCounter's count.js are vendored, and server data reaches JS via
# inert <script type="application/json"> blocks hydrated by
# globals.js — so script-src is 'self' with no inline, no eval, and
# no third-party origins. Styles are same-origin files too: the
# fonts are self-hosted (static/css/fonts.css) and no template or
# script writes a style attribute. Scripts may still set
# element.style through the DOM, which style-src does not govern.
_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "font-src 'self' data:; "
    "img-src 'self' data: https://*.goatcounter.com; "
    "connect-src 'self' https://*.goatcounter.com; "
    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
)



delivery.init_app(app)
app.register_blueprint(seo.bp)
app.register_blueprint(llms.bp)


@app.before_request
def _language_entry():
    # Honour a language chosen on another OATS property, but only for
    # a visitor landing on the root from elsewhere. See langpath.
    return langpath.entry_redirect()


@app.after_request
def _security_headers(resp):
    # Set hardening headers without clobbering route-set ones.
    # The path decides the language; the cookie only remembers it so
    # the other OATS subdomains can open in the same one.
    if resp.content_type.startswith("text/html"):
        langpath.remember(resp, lang_from_path(request.path))
    # Added token by token rather than assigned: Flask-Compress adds
    # Accept-Encoding to the same header, and a plain setdefault would
    # let whichever handler ran first silently drop the other's
    # values. Losing Cookie here would let a shared cache serve one
    # visitor's language to another.
    for token in ("Cookie", "Sec-Fetch-Site"):
        resp.vary.add(token)
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Content-Security-Policy", _CSP)
    return resp


def _alt_path(path: str, lang: str) -> str:
    # Path to the same page in the other language (for the switcher).
    # Latvian is the default (bare paths); English lives under /en.
    if lang == "en":
        return path[3:] or "/"          # strip leading "/en"
    return "/en" + ("" if path == "/" else path)


@app.context_processor
def inject_i18n():
    # Expose t(), lang, the alt-language path and the JS override map
    # to every template, derived from the current request path.
    lang = lang_from_path(request.path)
    t = make_t(lang)
    return {
        "t": t,
        "lang": lang,
        "alt_path": _alt_path(request.path, lang),
        "js_i18n": js_catalog(lang),
        "current_year": _date.today().year,
        # Bound to this request's language so templates never format
        # money by hand; see money.py and its mirror static/js/money.js.
        "eur": lambda value, decimals=0: format_eur(value, lang, decimals),
        "statutes": STATUTES,
        "data_updated": DATA_UPDATED,
        # The footer's links, socials and company line: oats.lv's
        # site-chrome.json for this language. Read through the module
        # so tests can swap SOURCE for an offline one.
        "site": site_chrome.SOURCE.get(lang),
        # Structured data for this route, already serialised. The name
        # and description are the page's own, so the machine-readable
        # copy says what the visible page says.
        "jsonld": jsonld.blocks_for(
            request.path, lang, t("Pension Scenario Simulator"),
            t("Monte Carlo scenarios for your Latvian 2nd & 3rd "
              "pillar pension, with a downloadable PDF report and "
              "AI review.")),
    }


@app.route('/favicon.ico')
def favicon():
    # Serve a real PNG (not a 301 to the SVG) so Chrome shows the icon.
    return send_from_directory(app.static_folder, 'favicon-32.png',
                               mimetype='image/png')


@app.context_processor
def inject_js_version():
    # Cache-bust static assets: newest mtime across JS and CSS, so an
    # edit to either bumps ?v= and clients fetch the fresh file.
    static = app.static_folder
    dirs = [('js', '.js'), ('css', '.css')]
    try:
        mtimes = [
            os.path.getmtime(os.path.join(static, sub, f))
            for sub, ext in dirs
            for f in os.listdir(os.path.join(static, sub))
            if f.endswith(ext)
        ]
        js_v = int(max(mtimes))
    except Exception:
        js_v = int(time.time())
    return {"js_v": js_v}


@app.context_processor
def inject_analytics():
    # GoatCounter code (public, cookieless). Empty → script omitted.
    return {"goatcounter": os.environ.get("GOATCOUNTER_CODE", "")}


def _age_from_birth(birth_year, birth_month):
    today = _date.today()
    age = today.year - birth_year
    if today.month < birth_month:
        age -= 1
    return max(0, age)


# Default input values used for the initial server-side render
_today = _date.today()
DEFAULTS = {
    "birth_year": _today.year - 30,
    "birth_month": _today.month,
    "retirement_age": 65,
    "balance": 12000,
    "gross_monthly": 1750,
    "selected_plan_name": "Swedbank dzīves cikla plāns 1990+",
    "manual_return": DEFAULT_RETURN,
    "salary_growth": 5,
    "inflation": 2.5,
    "payout_years": 18,
    "enable_switching": False,
    "switch_one_age": 50,
    "switch_one_plan_name": "SEB Sabalansētais plāns",
    "switch_two_age": 60,
    "switch_two_plan_name": "Swedbank Stabilitāte",
    # Loan widget pre-fill — empty strings render as no value attribute
    "mort_balance": "", "mort_end_month": "", "mort_end_year": "", "mort_bank_margin": "", "mort_euribor": "", "mort_actual_payment": "",
    "cred_balance": "", "cred_end_month": "", "cred_end_year": "", "cred_bank_margin": "", "cred_euribor": "", "cred_actual_payment": "",
    # Historical analysis inputs — empty by default so JS hides the result
    "p2l_start_year": "",
    "p2l_start_salary": "",
    "p2l_actual_contributions": "",
    # Follows the statutory schedule: 5% while the 2025-2028
    # transitional cut applies, 6% from 2029.
    "p2l_rate": round(contribution_rates(_date.today().year)[1] * 100, 1),
    # 1st-pillar NDC inputs — set via browser localStorage, empty by default
    "p1_capital": "",
    "p1_record_years": "",
    "p1_record_months": "",
    # Forward-sustainable: wage-sum growth net of a shrinking workforce
    # (below salary growth). The active scenario shifts it ±2pp.
    "p1_revaluation_rate": 4.5,
    # 3rd-pillar voluntary pension inputs
    "p3_balance": "",
    "p3_monthly": "",
    "p3_contribution_growth": 5.0,
    "p3_plan_name": "Swedbank Dinamika 18-49",
}

# Load personal JS data from local_config if available
_lc_prices: list = []
_lc_cost_basis: float = 0.0
try:
    from local_config import _DINAMIKA_PRICES as _lc_prices
except (ImportError, AttributeError):
    pass
try:
    from local_config import P3_COST_BASIS as _lc_cost_basis
except (ImportError, AttributeError):
    pass

LOCAL_DATA = {
    "dinamika_prices": _lc_prices,
    "p3_cost_basis": _lc_cost_basis,
}


@app.route("/lv")
@app.route("/lv/loans")
def _legacy_lv():
    # Pre-swap Latvian URLs → new bare paths (Latvian is now default).
    return redirect(request.path[3:] or "/", code=301)


@app.route("/")
@app.route("/en")
def index():
    # Compute the initial projection using default inputs
    d = DEFAULTS
    age = _age_from_birth(d["birth_year"], d["birth_month"])
    plan_schedule = build_plan_schedule(
        age=age,
        retirement_age=d["retirement_age"],
        selected_plan_name=d["selected_plan_name"],
        manual_return=d["manual_return"],
        enable_switching=d["enable_switching"],
        switch_one_age=d["switch_one_age"],
        switch_one_plan_name=d["switch_one_plan_name"],
        switch_two_age=d["switch_two_age"],
        switch_two_plan_name=d["switch_two_plan_name"],
    )
    apply_ceiling = should_apply_vsaoi_ceiling(
        age=age,
        retirement_age=d["retirement_age"],
        gross_monthly=d["gross_monthly"],
        salary_growth=d["salary_growth"],
    )
    projection = calculate_projection(
        age=age,
        retirement_age=d["retirement_age"],
        balance=d["balance"],
        gross_monthly=d["gross_monthly"],
        salary_growth=d["salary_growth"],
        inflation=d["inflation"],
        payout_years=d["payout_years"],
        apply_ceiling=apply_ceiling,
        plan_schedule=plan_schedule,
        manual_return=d["manual_return"],
        p2l_rate=d["p2l_rate"] / 100,
    )

    # Bundle constants and URLs for use in templates
    constants = {
        "VSAOI_CEILING": VSAOI_CEILING,
        "P2L_RATE": P2L_RATE,
        "PENSION_TAX_FREE_THRESHOLD": PENSION_TAX_FREE_THRESHOLD,
        "PENSION_TAX_RATE": PENSION_TAX_RATE,
    }
    urls = {
        "latvija_lv": LATVIJA_LV_P2L_URL,
        "manapensija": MANAPENSIJA_STATS_URL,
        "state_pension": STATE_PENSION_URL,
    }

    resp = make_response(render_template(
        "index.html",
        plans=PLANS,
        p3_plans=P3_PLANS,
        defaults=d,
        constants=constants,
        urls=urls,
        projection=projection,
        plan_schedule_json=json.dumps(plan_schedule),
        apply_ceiling=apply_ceiling,
        local_data=LOCAL_DATA,
    ))
    return resp


@app.route("/loans")
@app.route("/en/loans")
def loans():
    resp = make_response(render_template(
        "loans.html",
        defaults=DEFAULTS,
    ))
    return resp


_AI_SYSTEM_PROMPT = (
    "Tu esi pieredzējis Latvijas finanšu konsultants, kas palīdz cilvēkiem "
    "pieņemt lēmumus par 2. un 3. pensiju līmeņa izmaksu.\n\n"
    "Tavs uzdevums: novērtēt, vai konkrētajai personai būtu izdevīgāk "
    "(a) saņemt 2. un 3. līmeņa uzkrājumus kā vienreizēju izmaksu, "
    "(b) saglabāt kā programmēto pensiju (mēneša izmaksa no fonda), "
    "vai (c) iegādāties mūža pensijas polisi (annuitāti).\n\n"
    "Atbildē apsver: vecums, mūža ilgums (CSP statistika), nodokļi "
    "(25.5% IIN virs 1000 €/mēn 2. līmenim, 25.5% IIN peļņai 3. līmenim), "
    "alternatīvas investīcijas, mantojuma aspekts, drošības tīkls.\n\n"
    "Atbildi LATVIEŠU valodā, 4-6 īsas rindkopas, konkrēti, bez juridiskām "
    "atrunām. NAV finanšu padoms - tikai izglītojoša informācija."
)


def _build_recommend_prompt(d: dict) -> str:
    """Format calculator state into a structured prompt for the AI."""
    age = d.get("age", "—")
    ret_age = d.get("retirementAge", "—")
    yrs_to_ret = d.get("yearsToRetirement", "—")
    gender = d.get("gender", "—")
    scenario = d.get("scenario", "moderate")
    p1 = d.get("p1", {})
    p2 = d.get("p2", {})
    p3 = d.get("p3", {})
    return (
        f"Personas dati:\n"
        f"- Vecums: {age} gadi (dzimums: {gender})\n"
        f"- Pensionēšanās vecums: {ret_age} (pēc ~{yrs_to_ret} gadiem)\n"
        f"- Aktīvais scenārijs: {scenario}\n\n"
        f"1. līmenis (NDC):\n"
        f"- Pašreizējais kapitāls: {p1.get('capital', 0)} €\n"
        f"- Prognozētā mēneša pensija: {p1.get('monthly', 0)} €\n\n"
        f"2. līmenis (fondētais):\n"
        f"- Pašreizējais atlikums: {p2.get('balance', 0)} €\n"
        f"- Prognozētais kapitāls pensijai: {p2.get('finalBalance', 0)} €\n"
        f"- Programmētā mēneša izmaksa: {p2.get('monthlyAfterTax', 0)} €\n\n"
        f"3. līmenis (brīvprātīgais):\n"
        f"- Pašreizējais atlikums: {p3.get('balance', 0)} €\n"
        f"- Prognozētais kapitāls pensijai: {p3.get('finalBalance', 0)} €\n"
        f"- Mēneša izmaksa (neto): {p3.get('monthlyPayout', 0)} €\n\n"
        f"Jautājums: kā šai personai izdevīgāk saņemt 2. un 3. līmeņa "
        f"uzkrājumus pensionējoties?"
    )


# The one text a visitor reads when the recommendation cannot be made.
# static/js/ai_recommend.js holds the same words for a lost connection.
AI_UNAVAILABLE = (
    "The AI recommendation is not available right now. Try again later.")


def _recommend_failed(reason: str, status: int):
    """Log why no recommendation came and answer with the plain text.
    `reason` must hold no provider message: it can repeat the prompt,
    which carries the visitor's figures, or name the account."""
    app.logger.warning("AI recommendation failed: %s", reason)
    return jsonify({"error": AI_UNAVAILABLE}), status


def _temperature(payload: dict) -> float:
    """The requested temperature, clamped to 0.0-1.0. Default 0.7."""
    try:
        wanted = float(payload.get("temperature", 0.7))
    except (TypeError, ValueError):
        wanted = 0.7
    return max(0.0, min(1.0, wanted))


@app.route("/api/recommend", methods=["POST"])
def api_recommend():
    # Per-IP hourly cap: this is an unauthenticated, paid LLM endpoint.
    if not rate_limit.allow(f"rec:{_client_ip()}", REC_LIMIT, 3600):
        return jsonify({"error": "Too many requests, try later."}), 429
    # Lazy import: keep app boot fast even if anthropic isn't installed
    try:
        from anthropic import Anthropic
    except ImportError:
        return _recommend_failed("anthropic package not installed", 500)

    if not os.environ.get("ANTHROPIC_API_KEY"):
        return _recommend_failed("ANTHROPIC_API_KEY not set", 500)

    payload = request.get_json(silent=True) or {}
    temperature = _temperature(payload)
    prompt = _build_recommend_prompt(payload)

    # Global daily ceiling on paid calls (independent of the DeepSeek
    # budget), reserved only once we're about to hit the API.
    if not ai_budget.try_consume(
            limit=REC_DAILY_LIMIT, path=REC_BUDGET_FILE):
        return jsonify(
            {"error": "Daily recommendation limit reached."}), 429
    client = Anthropic()
    try:
        msg = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=800,
            temperature=temperature,
            system=_AI_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        code = getattr(exc, "status_code", None)
        return _recommend_failed(f"{type(exc).__name__} status={code}", 502)

    text = "".join(
        block.text for block in msg.content if getattr(block, "type", "") == "text"
    )
    return jsonify({
        "text": text,
        "temperature": temperature,
        "usage": {
            "input_tokens": msg.usage.input_tokens,
            "output_tokens": msg.usage.output_tokens,
        },
    })


def _client_ip() -> str:
    # First hop in X-Forwarded-For (set by a proxy) else the peer addr.
    fwd = request.headers.get("X-Forwarded-For", "")
    return rate_limit.client_key(
        fwd.split(",")[0].strip() or request.remote_addr or "unknown")


@app.route("/export/pdf", methods=["POST"])
@app.route("/en/export/pdf", methods=["POST"])
def export_pdf():
    # Build the PDF retirement report from the posted calculator
    # state, localized to the request path's language, and count it.
    # Per-IP throttle in front of the AI call (see rate_limit).
    if not rate_limit.allow(f"pdf:{_client_ip()}", EXPORT_LIMIT, 3600):
        return make_response(("Too many requests, try later.", 429))
    lang = lang_from_path(request.path)
    payload = request.get_json(silent=True) or {}
    date_str = _date.today().isoformat()
    # Short DeepSeek verdict; None (graceful fallback) if key/API absent.
    review = ai_review.generate_review(payload, lang)
    blob = build_report_pdf(payload, make_t(lang), date_str, review)
    total = download_counter.increment()
    app.logger.info("pdf export #%d", total)

    resp = make_response(blob)
    resp.headers["Content-Type"] = "application/pdf"
    resp.headers["Content-Disposition"] = (
        f'attachment; filename="pension-report-{date_str}.pdf"'
    )
    resp.headers["X-Download-Count"] = str(total)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/download-count")
def api_download_count():
    # Read-only total downloads — handy once the app is live.
    return jsonify({"count": download_counter.read_count()})


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5001)
