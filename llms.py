"""The site described in Markdown, for AI tools.

Two doors to one text: /llms.txt, the file AI tools ask for, and the
home page itself when a request prefers Markdown (Accept:
text/markdown). An agent reads a dozen lines of Markdown more
reliably than the simulator's HTML, most of which is a form and
charts drawn by JavaScript. oatscheck.com serves its llms.txt the
same two ways.

The text is English, the convention for llms.txt. Titles and
descriptions are the pages' own strings and the company lines come
from the footer data, so the Markdown says what the pages say.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from flask import Blueprint, Response, request

import site_chrome
from i18n import make_t
from seo import CACHE, SITE, en_path

# The two addresses of the home page, Latvian and English.
HOME_PATHS = ("/", "/en")
MARKDOWN = "text/markdown"
# Each page's title and description, as templates/base.html and
# templates/loans.html print them. Keys of the translation catalogue.
PAGES = (
    ("/", "Pension Scenario Simulator",
     "Monte Carlo scenarios for your Latvian 2nd & 3rd pillar pension, "
     "with a downloadable PDF report and AI review."),
    ("/loans", "Loan Calculator",
     "Compare loan and mortgage repayment scenarios alongside your "
     "Latvian pension projection."),
)

bp = Blueprint("llms", __name__)


def _page_lines() -> list[str]:
    """One link per page and language: the English page with its
    description, then its Latvian twin under its Latvian title."""
    lv = make_t("lv")
    lines = []
    for path, title, about in PAGES:
        lines.append(f"- [{title}]({SITE}{en_path(path)}): {about}")
        lines.append(f"- [{lv(title)}]({SITE}{path}): in Latvian")
    return lines


def _plain(text: str) -> str:
    """`text` as one line of Markdown that stays text. The footer data
    is fetched from another host, so a line break, a link or a tag in
    it must not turn into structure."""
    one_line = " ".join(text.split())
    text = re.sub(r"([\\\[\]<>`*_~&])", r"\\\1", one_line)
    # A leading marker makes a heading or a list even inside an item.
    text = re.sub(r"^([#+=-])", r"\\\1", text)
    return re.sub(r"^(\d+)([.)])", r"\1\\\2", text)


def _link(link: dict) -> str:
    """A footer link as Markdown. Whitespace, brackets and quotes in
    the address are percent-encoded, so the link cannot close early."""
    target = quote(link["href"], safe=":/?#&=@%+,;~.-_")
    return f"[{_plain(link['label'])}]({target})"


def _company_lines() -> list[str]:
    """Who runs the site and how to reach them, from the footer data
    oatscheck.com publishes (see site_chrome)."""
    site = site_chrome.SOURCE.get("en")
    return [
        f"- {_plain(site['legal'])} {_plain(site['reg_line'])}",
        f"- {_link(site['contact'])}",
        f"- {_link(site['privacy'])}",
    ]


def markdown() -> str:
    """The whole description. Starts with a Markdown heading, which
    is how a reader tells an llms.txt from an error page."""
    _, title, about = PAGES[0]
    return "\n".join([
        f"# {title}", "", f"> {about}", "",
        "Free to use, in Latvian and English. Inputs are saved in the "
        "visitor's browser.", "",
        "## Pages", "", *_page_lines(), "",
        "## Company", "", *_company_lines(), ""])


def wants_markdown() -> bool:
    """True when the request names Markdown and does not rank HTML
    above it. A browser, or a client that accepts anything, keeps
    getting the page: neither names Markdown."""
    accept = request.accept_mimetypes
    named = any(mime == MARKDOWN for mime, _ in accept)
    # Markdown first: AI tools send both types with no q value, and
    # best_match gives a tie to the first candidate.
    return named and accept.best_match((MARKDOWN, "text/html")) == MARKDOWN


@bp.get("/llms.txt")
def llms_txt():
    """The description as a plain text file, so a browser shows it."""
    return Response(markdown(), mimetype="text/plain",
                    headers={"Cache-Control": CACHE})


@bp.before_app_request
def _markdown_home():
    """Answer the home page in Markdown when the request asks for it.
    Returns None otherwise, and the normal route runs."""
    if (request.method == "GET" and request.path in HOME_PATHS
            and wants_markdown()):
        return Response(markdown(), mimetype=MARKDOWN,
                        headers={"Cache-Control": CACHE})
    return None


@bp.after_app_request
def _vary_on_accept(resp):
    """The home page has two forms, so a cache must key on Accept.
    Added as a token: other handlers add theirs to the same header."""
    if request.path in HOME_PATHS:
        resp.vary.add("Accept")
    return resp
