"""The Markdown description for AI tools: /llms.txt and the home page
when a request prefers Markdown. A browser must keep getting HTML."""
from __future__ import annotations

import pytest

import llms
from app import app

BROWSER = ("text/html,application/xhtml+xml,application/xml;q=0.9,"
           "image/avif,image/webp,*/*;q=0.8")
# What an AI agent sends: Markdown first, HTML as the fallback.
AGENT = "text/markdown, text/html;q=0.5"


def get(path, accept=None):
    """GET `path`, uncompressed, with an optional Accept header."""
    headers = {"Accept-Encoding": "identity"}
    if accept is not None:
        headers["Accept"] = accept
    return app.test_client().get(path, headers=headers)


def test_llms_txt_is_a_markdown_file_a_browser_can_show():
    r = get("/llms.txt")
    assert r.status_code == 200
    assert r.mimetype == "text/plain"
    assert r.data.decode().startswith("# Pension Scenario Simulator\n")


def test_llms_txt_links_every_page_in_both_languages():
    body = get("/llms.txt").data.decode()
    for path in ("/", "/en", "/loans", "/en/loans"):
        assert f"(https://pension.oats.lv{path})" in body, path


def test_llms_txt_names_the_company_without_an_address():
    body = get("/llms.txt").data.decode()
    assert "40203754767" in body
    assert "@" not in body


@pytest.mark.parametrize("path", llms.HOME_PATHS)
def test_the_home_page_answers_in_markdown_when_asked(path):
    r = get(path, AGENT)
    assert r.status_code == 200
    assert r.mimetype == "text/markdown"
    assert r.data.decode() == llms.markdown()


@pytest.mark.parametrize("accept", [BROWSER, "*/*", None, "text/html"])
@pytest.mark.parametrize("path", llms.HOME_PATHS)
def test_everyone_else_gets_the_page(path, accept):
    r = get(path, accept)
    assert r.mimetype == "text/html"
    assert b"<!DOCTYPE html>" in r.data[:200] or b"<html" in r.data[:300]


@pytest.mark.parametrize("accept", [AGENT, BROWSER])
def test_a_cache_keys_the_home_page_on_accept(accept):
    """Both forms name Accept, and keep the tokens other handlers set."""
    vary = get("/", accept).headers["Vary"]
    for token in ("Accept", "Cookie", "Sec-Fetch-Site"):
        assert token in [v.strip() for v in vary.split(",")], token


def test_other_pages_have_no_markdown_form():
    r = get("/loans", AGENT)
    assert r.mimetype == "text/html"
    assert "Accept" not in [
        v.strip() for v in r.headers["Vary"].split(",")]
