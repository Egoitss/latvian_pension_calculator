"""Where the oats.lv header and footer come from: site-chrome.json.

oats.lv publishes the menu, socials and company line in one file. The
app reads it, keeps it for an hour, and falls back to the copy saved
in site_data/ when oats.lv cannot be reached or sends a shape it
does not know. Fetches are faked: the suite stays offline.
"""
import json
from fnmatch import fnmatch
from pathlib import Path

import pytest

import site_chrome
from site_chrome import SiteChrome

SAVED = site_chrome.SAVED_COPY


def saved() -> dict:
    """The copy shipped with the app, parsed."""
    return json.loads(SAVED.read_text("utf-8"))


def changed(label: str) -> dict:
    """The saved copy with the first Latvian nav label replaced."""
    data = saved()
    data["lv"]["nav"][0]["label"] = label
    return data


class Clock:
    """Hand-set clock."""

    def __init__(self):
        """Start at a fixed time."""
        self.now = 1000.0

    def __call__(self) -> float:
        """Return the current fake time."""
        return self.now


def counting(answers):
    """A fake fetch that returns `answers` in turn and counts calls.

    An answer that is an exception is raised instead of returned.
    """
    calls = []

    def fetch(url: str) -> bytes:
        """Return or raise the next answer."""
        calls.append(url)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer).encode()
    fetch.calls = calls
    return fetch


def test_saved_copy_is_a_valid_file():
    """The fallback itself passes the checks the live file must."""
    data = saved()
    assert site_chrome.valid(data)
    assert [s["label"] for s in data["en"]["socials"]][:3] == [
        "LinkedIn", "Facebook", "Threads"]


def test_live_file_wins_over_the_saved_copy():
    """A change on oats.lv shows without an app deploy."""
    source = SiteChrome(fetch=counting([changed("Mājas")]), now=Clock())
    assert source.get("lv")["nav"][0]["label"] == "Mājas"


def test_file_is_fetched_once_per_hour():
    """Pages within the hour reuse the copy; after it, one refetch."""
    clock = Clock()
    fetch = counting([changed("A"), changed("B")])
    source = SiteChrome(fetch=fetch, now=clock)
    source.get("lv")
    clock.now += site_chrome.TTL_S - 1
    assert source.get("en") and len(fetch.calls) == 1
    clock.now += 2
    assert source.get("lv")["nav"][0]["label"] == "B"
    assert fetch.calls == [site_chrome.URL, site_chrome.URL]


def test_unreachable_site_falls_back_and_waits_before_retrying():
    """No oats.lv: the saved copy, and no new try on every page."""
    clock = Clock()
    fetch = counting([OSError("down")])
    source = SiteChrome(fetch=fetch, now=clock)
    assert source.get("lv") == saved()["lv"]
    source.get("lv")
    assert len(fetch.calls) == 1


def test_failed_refresh_keeps_the_last_good_file():
    """An outage after a good fetch keeps that fetch, not the saved."""
    clock = Clock()
    source = SiteChrome(fetch=counting([changed("Live"), OSError()]),
                        now=clock)
    source.get("lv")
    clock.now += site_chrome.TTL_S + 1
    assert source.get("lv")["nav"][0]["label"] == "Live"


@pytest.mark.parametrize("bad", [
    {"version": 2, "lv": {}, "en": {}},
    {"version": 1, "lv": saved()["lv"]},
    "not an object",
])
def test_unknown_shape_is_refused(bad):
    """A file this app cannot read whole is never half used."""
    source = SiteChrome(fetch=counting([bad]), now=Clock())
    assert source.get("en") == saved()["en"]


@pytest.mark.parametrize("icon", [
    '<svg><script>alert(1)</script></svg>',
    '<svg onload="x()"><path d="M0 0"/></svg>',
    '<img src=x>',
])
def test_icon_that_is_not_plain_svg_is_refused(icon):
    """Icons are printed as markup, so only svg with paths passes."""
    data = saved()
    data["en"]["socials"][0]["icon"] = icon
    assert not site_chrome.valid(data)


def test_relative_or_script_link_is_refused():
    """Every link must be an https URL: the app lives on other hosts."""
    data = saved()
    data["lv"]["footer_nav"][0]["href"] = "javascript:alert(1)"
    assert not site_chrome.valid(data)


def test_saved_copy_ships_in_the_docker_image():
    """The Dockerfile copies the whole repo; .dockerignore must not
    drop the saved copy or its folder, or the fallback is missing."""
    repo = Path(__file__).resolve().parent.parent
    relative = SAVED.relative_to(repo)
    parts = [str(relative)] + [str(p) for p in relative.parents][:-1]
    lines = (repo / ".dockerignore").read_text().splitlines()
    patterns = [line.strip().rstrip("/") for line in lines
                if line.strip() and not line.startswith("#")]
    assert not [p for p in patterns for part in parts
                if fnmatch(part, p) or fnmatch(relative.name, p)]
