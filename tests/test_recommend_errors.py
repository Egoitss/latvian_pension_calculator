"""What a visitor reads when the AI recommendation cannot be made.

The provider's error text can name the account, the model or the key.
It belongs in the server log, and the visitor's figures do not."""
from __future__ import annotations

import logging
import sys
import types
from collections import defaultdict, deque

import pytest

import app as app_module
import rate_limit
from page_helpers import ROOT

SECRET = "invalid x-api-key sk-ant-1234 for org acme"
SALARY = 54321


class _Refused(Exception):
    """A provider error with a status, as the SDK raises it."""

    status_code = 401


def _failing_sdk():
    """A stand-in for the anthropic package whose every call fails."""
    def create(**kwargs):
        """Refuse, repeating the prompt as a provider error can."""
        raise _Refused(SECRET + " " + str(kwargs["messages"]))
    client = types.SimpleNamespace(
        messages=types.SimpleNamespace(create=create))
    return types.SimpleNamespace(Anthropic=lambda: client)


@pytest.fixture
def ask(monkeypatch):
    """Post one request with a fresh rate limit and an open budget."""
    monkeypatch.setattr(rate_limit, "_hits", defaultdict(deque))
    monkeypatch.setattr(app_module.ai_budget, "try_consume",
                        lambda **kw: True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setitem(sys.modules, "anthropic", _failing_sdk())
    return lambda: app_module.app.test_client().post(
        "/api/recommend", json={"p2": {"balance": SALARY}})


def test_a_provider_error_never_reaches_the_visitor(ask, caplog):
    """The log names the error type and status, and nothing private."""
    with caplog.at_level(logging.WARNING):
        r = ask()
    assert r.status_code == 502
    assert r.get_json() == {"error": app_module.AI_UNAVAILABLE}
    assert "_Refused" in caplog.text and "401" in caplog.text
    for private in ("sk-ant", "acme", str(SALARY)):
        assert private not in caplog.text, private


def test_a_missing_key_is_not_named_to_the_visitor(ask, monkeypatch):
    """A server without a key gives the same plain message."""
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    r = ask()
    assert r.status_code == 500
    assert r.get_json() == {"error": app_module.AI_UNAVAILABLE}


def test_a_missing_package_is_not_named_to_the_visitor(ask, monkeypatch):
    """A server without the SDK gives the same plain message."""
    monkeypatch.setitem(sys.modules, "anthropic", None)
    r = ask()
    assert r.status_code == 500
    assert r.get_json() == {"error": app_module.AI_UNAVAILABLE}


def test_the_message_has_a_latvian_text():
    """The Latvian page must not show the English sentence."""
    latvian = app_module.make_t("lv")(app_module.AI_UNAVAILABLE)
    assert latvian != app_module.AI_UNAVAILABLE


def test_the_page_script_shows_the_same_message():
    """A dropped connection or a proxy error page never reaches the
    route, so the script holds the message too."""
    script = (ROOT / "static/js/ai_recommend.js").read_text("utf-8")
    assert app_module.AI_UNAVAILABLE in script
    assert "err.message" not in script
