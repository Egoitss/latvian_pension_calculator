"""The page footer is the full oats.lv footer, read from one file.

Section links, the other OATS apps, the socials and the company line
all come from oats.lv's site-chrome.json (the saved copy here, since
the suite is offline). Only the "data updated" stamp is this app's
own, and it stays in the base row.
"""
import html
import json
import re

import pytest

import site_chrome
from data import DATA_UPDATED
from page_helpers import page

SOCIALS = ["LinkedIn", "Facebook", "Threads", "Bluesky", "Contra",
           "GitHub", "X"]
# Page path, language block, the app's own stamp label.
PAGES = [("/", "lv", "Dati atjaunoti:"), ("/en", "en", "Data updated:")]


def _saved(lang: str) -> dict:
    """One language's block from the saved copy."""
    data = json.loads(site_chrome.SAVED_COPY.read_text("utf-8"))
    return data[lang]


def _footer(path: str) -> str:
    """The rendered <footer> of `path`, markup unescaped for matching."""
    found = re.search(r'<footer class="o-foot">.*?</footer>',
                      page(path), re.S)
    assert found, f"no o-foot footer on {path}"
    return html.unescape(found.group(0))


def _part(footer: str, css_class: str) -> str:
    """The inner markup of the first element carrying `css_class`."""
    found = re.search(rf'class="{css_class}">(.*?)</(?:nav|div)>',
                      footer, re.S)
    assert found, f"no .{css_class} in footer"
    return found.group(1)


@pytest.mark.parametrize("path,lang,_stamp", PAGES)
def test_nav_row_lists_site_sections_then_apps(path, lang, _stamp):
    """footer_nav then apps, labels and hrefs from the file, in order."""
    block = _saved(lang)
    nav = _part(_footer(path), "o-foot-nav")
    links = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav)
    expected = [(item["href"], item["label"])
                for item in block["footer_nav"] + block["apps"]]
    assert links == expected


@pytest.mark.parametrize("path,lang,_stamp", PAGES)
def test_social_row_has_the_seven_icons(path, lang, _stamp):
    """Seven socials, named by aria-label, each an inline svg icon."""
    social = _part(_footer(path), "o-foot-social")
    labels = re.findall(r'aria-label="([^"]+)"><svg', social)
    assert labels == SOCIALS
    hrefs = re.findall(r'<a href="([^"]+)" rel="noopener noreferrer"',
                       social)
    assert hrefs == [s["href"] for s in _saved(lang)["socials"]]


@pytest.mark.parametrize("path,lang,stamp", PAGES)
def test_base_row_is_the_company_line_plus_the_data_stamp(path, lang,
                                                          stamp):
    """Company line from the file; the app's data stamp kept."""
    block = _saved(lang)
    base = _part(_footer(path), "o-foot-base")
    assert f'<span class="o-foot-word">{block["legal"]}</span>' in base
    assert block["reg_line"] in base
    for key in ("privacy", "contact"):
        link = f'<a href="{block[key]["href"]}">{block[key]["label"]}</a>'
        assert link in base
    copy = " ".join(base.split())
    assert f'{block["legal"]}. {block["rights"]}.' in copy
    assert f"{stamp} {DATA_UPDATED}" in copy


def test_a_change_in_the_file_reaches_the_footer(monkeypatch):
    """Nothing in the footer is hand-written: edit the file, see it."""
    data = json.loads(site_chrome.SAVED_COPY.read_text("utf-8"))
    data["lv"]["reg_line"] = "Reģ. Nr. 00000000000"
    data["lv"]["footer_nav"][0]["label"] = "Jauna sadaļa"
    source = site_chrome.SiteChrome(
        fetch=lambda url: json.dumps(data).encode())
    monkeypatch.setattr(site_chrome, "SOURCE", source)
    footer = _footer("/")
    assert "Reģ. Nr. 00000000000" in footer
    assert ">Jauna sadaļa</a>" in footer
    assert "40203754767" not in footer


def test_the_social_icons_wrap_on_a_phone():
    """Seven 44px squares and their gaps are 356px wide, more than a
    360 or 390px phone has between the margins."""
    css = (site_chrome.SAVED_COPY.parent.parent
           / "static/css/o-footer.css").read_text("utf-8")
    rule = re.search(r"\.o-foot-social \{(.*?)\}", css, re.S).group(1)
    assert "flex-wrap: wrap" in rule
