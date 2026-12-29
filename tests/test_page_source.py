"""What the served pages give away or depend on.

The OATS scanner reported four things on this site (29 Dec 2026): a
stylesheet from another origin without an integrity hash, a CSP that
allowed inline styles, a Referrer-Policy that told other sites where a
visitor came from, and a contact address readable in the page source.
These pin the fixes on every page.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import app

PAGES = ("/", "/en", "/loans", "/en/loans")
STATIC = Path(__file__).resolve().parent.parent / "static"
# The pattern the scanner uses for a harvestable address.
ADDRESS = re.compile(
    r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63}")
# Any stylesheet, script, font or image loaded from another site.
THIRD_PARTY = re.compile(r'(?:src|href)="https?://[^"]+"[^>]*'
                         r'(?:rel="stylesheet"|as="font")'
                         r'|<script[^>]+src="https?://'
                         r'|rel="stylesheet"[^>]+href="https?://')


def page(path):
    """The response for `path`, uncompressed."""
    return app.test_client().get(
        path, headers={"Accept-Encoding": "identity"})


def directive(csp: str, name: str) -> list:
    """The sources of one CSP directive."""
    for part in csp.split(";"):
        words = part.split()
        if words and words[0] == name:
            return words[1:]
    return []


@pytest.mark.parametrize("path", PAGES)
def test_styles_and_fonts_come_from_this_site_only(path):
    csp = page(path).headers["Content-Security-Policy"]
    assert directive(csp, "style-src") == ["'self'"]
    assert "https:" not in " ".join(directive(csp, "font-src"))
    assert directive(csp, "object-src") == ["'none'"]


@pytest.mark.parametrize("path", PAGES)
def test_no_page_loads_a_stylesheet_or_script_from_another_site(path):
    body = page(path).data.decode()
    assert not THIRD_PARTY.search(body)
    assert "fonts.googleapis.com" not in body
    assert "fonts.gstatic.com" not in body


@pytest.mark.parametrize("path", PAGES)
def test_no_page_writes_a_style_attribute(path):
    """style-src 'self' would drop it silently in the browser."""
    body = page(path).data.decode()
    assert not re.search(r"<[^>]+\sstyle=", body)
    assert "<style" not in body


def test_every_font_file_the_stylesheet_names_is_shipped():
    css = (STATIC / "css" / "fonts.css").read_text("utf-8")
    names = re.findall(r'url\("\.\./fonts/([^"]+)"\)', css)
    assert len(names) == 8
    for name in names:
        assert (STATIC / "fonts" / name).is_file(), name


@pytest.mark.parametrize("path", PAGES)
def test_other_sites_do_not_learn_where_a_visitor_came_from(path):
    assert page(path).headers["Referrer-Policy"] == "same-origin"


@pytest.mark.parametrize("path", PAGES)
def test_no_contact_address_is_readable_in_the_source(path):
    assert ADDRESS.findall(page(path).data.decode()) == []
