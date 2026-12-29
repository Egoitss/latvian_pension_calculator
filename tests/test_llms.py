"""The Markdown description for AI tools: /llms.txt and the home page
when a request prefers Markdown. A browser must keep getting HTML."""
from __future__ import annotations

import pytest

import llms
from page_helpers import get, page

BROWSER = ("text/html,application/xhtml+xml,application/xml;q=0.9,"
           "image/avif,image/webp,*/*;q=0.8")
# What an AI agent sends: Markdown first, HTML as the fallback.
AGENT = "text/markdown, text/html;q=0.5"


def test_llms_txt_is_a_markdown_file_a_browser_can_show():
    r = get("/llms.txt")
    assert r.status_code == 200
    assert r.mimetype == "text/plain"
    assert r.data.decode().startswith("# Pension Scenario Simulator\n")


def test_llms_txt_links_every_page_in_both_languages():
    body = page("/llms.txt")
    for path in ("/", "/en", "/loans", "/en/loans"):
        assert f"(https://pension.oats.lv{path})" in body, path


def test_llms_txt_names_the_company_without_an_address():
    body = page("/llms.txt")
    assert "40203754767" in body
    assert "@" not in body


def test_footer_data_stays_text_in_the_markdown(monkeypatch):
    """The company lines come from another host. A tag, a link or a
    line break in them must not become structure in the Markdown."""
    link = {"label": "[x](https://evil.example)\n# Label",
            "href": "https://oatscheck.com/a b)(<x>\"y"}
    hostile = {"legal": "OATS <script>x</script>\n\n# Heading",
               "reg_line": "`code` *bold*",
               "contact": link, "privacy": link}
    monkeypatch.setattr(llms.site_chrome.SOURCE, "get",
                        lambda lang: hostile)
    company = llms.markdown().split("## Company")[1]
    assert "\n# " not in company
    for raw in ("<script>", "[x]", "`code`", "*bold*"):
        assert raw not in company, raw
    target = company.split("](https://oatscheck")[1].split(")")[0]
    assert not set(target) & set(' (<>"'), target


@pytest.mark.parametrize("text, shown", [
    ("# Heading", "\\# Heading"), ("- item", "\\- item"),
    ("1. step", "1\\. step"), ("_em_ ~~s~~ &lt;", "\\_em\\_ \\~\\~s\\~\\~ \\&lt;"),
    ("SIA OATS, reg. no. 40203754767", "SIA OATS, reg. no. 40203754767"),
])
def test_a_marker_in_footer_text_is_escaped(text, shown):
    """A leading marker makes a heading or a list even inside an item."""
    assert llms._plain(text) == shown


# How AI tools ask in practice: both types, often with no q value.
AGENTS = [AGENT, "text/markdown, text/html", "text/markdown, text/html, */*"]


@pytest.mark.parametrize("accept", AGENTS)
@pytest.mark.parametrize("path", llms.HOME_PATHS)
def test_the_home_page_answers_in_markdown_when_asked(path, accept):
    r = get(path, accept=accept)
    assert r.status_code == 200
    assert r.mimetype == "text/markdown"
    assert r.data.decode() == llms.markdown()


@pytest.mark.parametrize("accept", [
    BROWSER, "*/*", None, "text/html", "text/html, text/markdown;q=0.5"])
@pytest.mark.parametrize("path", llms.HOME_PATHS)
def test_everyone_else_gets_the_page(path, accept):
    r = get(path, accept=accept)
    assert r.mimetype == "text/html"
    assert b"<!DOCTYPE html>" in r.data[:200] or b"<html" in r.data[:300]


@pytest.mark.parametrize("accept", [AGENT, BROWSER])
def test_a_cache_keys_the_home_page_on_accept(accept):
    """Both forms name Accept, and keep the tokens other handlers set."""
    vary = get("/", accept=accept).headers["Vary"]
    for token in ("Accept", "Cookie", "Sec-Fetch-Site"):
        assert token in [v.strip() for v in vary.split(",")], token


def test_other_pages_have_no_markdown_form():
    r = get("/loans", accept=AGENT)
    assert r.mimetype == "text/html"
    assert "Accept" not in [
        v.strip() for v in r.headers["Vary"].split(",")]
