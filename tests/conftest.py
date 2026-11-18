"""Shared pytest setup. Tests stay offline: the oats.lv footer comes
from the saved copy, never from a fetch of
https://oats.lv/site-chrome.json."""
import pytest

import site_chrome


@pytest.fixture(autouse=True)
def offline_site_chrome(monkeypatch):
    """Every test reads the saved site-chrome copy."""
    monkeypatch.setattr(site_chrome, "SOURCE",
                        site_chrome.SiteChrome(fetch=None))
