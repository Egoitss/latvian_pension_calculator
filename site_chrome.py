"""The oats.lv footer data, read from oats.lv itself.

The site's build publishes https://oats.lv/site-chrome.json: the menu,
the footer links, the socials with their icons and the company line,
in Latvian and English. The site's content files are the one place to
edit them, and templates/_footer.html prints this app's footer from
it. This module fetches that file at most once an hour and keeps the
last good copy. When oats.lv cannot be reached, or sends a shape this
code does not know, pages use the copy saved in
`site_data/site-chrome.json`, so a page never waits on oats.lv for
more than one short timeout an hour and never renders half a footer.
Refresh the saved copy with `tools/save_site_chrome.py`.

Icons are printed as markup, so `valid` lets through only an `<svg>`
holding `<path>` elements, and only https links.
"""
import json
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

URL = "https://oats.lv/site-chrome.json"
SAVED_COPY = Path(__file__).resolve().parent / "site_data" \
    / "site-chrome.json"
VERSION = 1
TTL_S = 3600
TIMEOUT_S = 3
LANGS = ("lv", "en")
TEXT_KEYS = ("legal", "reg_line", "rights", "lang_title")
LINK_KEYS = ("home", "privacy", "contact")
LIST_KEYS = ("nav", "footer_nav", "apps", "socials")
# One svg element holding only path elements. An attribute name may
# not start with "on", so no event handler gets through.
_ATTR = r' (?![oO][nN])[a-zA-Z-]+="[^"<>]*"'
_ICON = re.compile(rf'<svg(?:{_ATTR})*>(?:<path(?:{_ATTR})*\s?/>)+</svg>')


def _fetch(url: str) -> bytes:
    """GET `url` with a short timeout; raises OSError on failure."""
    request = urllib.request.Request(url, headers={
        "User-Agent": "pension-calc site-chrome"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return response.read()


def _link_ok(link) -> bool:
    """A {label, href} with text and an https href."""
    return (isinstance(link, dict) and isinstance(link.get("label"), str)
            and str(link.get("href", "")).startswith("https://"))


def _lang_ok(block) -> bool:
    """One language's block has every key with the right shape."""
    if not isinstance(block, dict):
        return False
    if not all(isinstance(block.get(k), str) for k in TEXT_KEYS):
        return False
    if not all(_link_ok(block.get(k)) for k in LINK_KEYS):
        return False
    lists = [block.get(k) for k in LIST_KEYS]
    if not all(isinstance(items, list) for items in lists):
        return False
    if not all(_link_ok(item) for items in lists for item in items):
        return False
    return all(_ICON.fullmatch(str(s.get("icon", "")))
               for s in block["socials"])


def valid(data) -> bool:
    """True when `data` is a site-chrome file this code can print."""
    return (isinstance(data, dict) and data.get("version") == VERSION
            and all(_lang_ok(data.get(lang)) for lang in LANGS))


def _load_saved() -> dict:
    """The copy shipped with the app. Raises if it is broken, since a
    broken fallback is a build error, not an outage."""
    data = json.loads(SAVED_COPY.read_text("utf-8"))
    if not valid(data):
        raise ValueError(f"{SAVED_COPY} is not a valid site-chrome file")
    return data


class SiteChrome:
    """The current site-chrome data: live, cached, or the saved copy.

    `fetch` returns the raw bytes of `URL` (raising on failure) and
    `now` returns seconds; both are injected so tests stay offline.
    `fetch=None` never goes online and always uses the saved copy.
    """

    def __init__(self, fetch: Optional[Callable[[str], bytes]] = _fetch,
                 now: Callable[[], float] = time.time):
        """Start with nothing fetched; the first `get` tries oats.lv."""
        self._fetch = fetch
        self._now = now
        self._data: Optional[dict] = None
        self._next_try = 0.0
        self._lock = threading.Lock()

    def _refresh(self) -> None:
        """Try oats.lv once and keep the answer if it is valid. Either
        way the next try waits TTL_S, so an outage costs one timeout
        an hour, not one per page."""
        self._next_try = self._now() + TTL_S
        try:
            data = json.loads(self._fetch(URL))
        except (OSError, ValueError):
            return
        if valid(data):
            self._data = data

    def get(self, lang: str) -> dict:
        """The block for `lang` ("lv" or "en")."""
        with self._lock:
            if self._fetch is not None and self._now() >= self._next_try:
                self._refresh()
            if self._data is None:
                self._data = _load_saved()
            return self._data[lang]


# The app's one instance. Tests replace it with an offline one.
SOURCE = SiteChrome()
