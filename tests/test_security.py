import os
import sys
import types
from collections import defaultdict, deque

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path

import yaml

import ai_budget
import ai_review
import rate_limit

ROOT = Path(__file__).parent.parent


# ── daily AI budget (spend ceiling) ────────────────────────────

def test_budget_caps_daily_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_BUDGET_FILE", str(tmp_path / "b.json"))
    monkeypatch.setenv("AI_DAILY_LIMIT", "2")
    assert ai_budget.remaining() == 2
    assert ai_budget.try_consume() is True
    assert ai_budget.try_consume() is True
    assert ai_budget.try_consume() is False          # 3rd blocked
    assert ai_budget.remaining() == 0


def test_budget_zero_disables_ai(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_BUDGET_FILE", str(tmp_path / "b.json"))
    monkeypatch.setenv("AI_DAILY_LIMIT", "0")
    assert ai_budget.try_consume() is False


def test_review_skips_when_budget_exhausted(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(ai_budget, "try_consume", lambda: False)
    # Returns None without ever calling the API.
    out = ai_review.generate_review(
        {"scenarios": {"moderate": {"realMonthly": 500}}}, "en")
    assert out is None


# ── per-IP rate limiter ────────────────────────────────────────

def test_one_ipv6_subscriber_is_one_visitor():
    # A home line is handed a whole /64: counting single addresses
    # would give it a fresh limit for every address it picks.
    key = rate_limit.client_key
    assert key("2001:db8:1:2::a") == key("2001:db8:1:2:9::b")
    assert key("2001:db8:1:2::a") != key("2001:db8:1:3::a")


def test_ipv4_and_unknown_addresses_are_kept_as_they_are():
    key = rate_limit.client_key
    assert key("192.0.2.7") == key("::ffff:192.0.2.7") == "192.0.2.7"
    assert key("unknown") == "unknown"


def test_the_proxy_can_see_an_ipv6_visitor():
    # Without an IPv6 network of its own, Docker hands Caddy every
    # IPv6 visitor under one internal address, so all of them share
    # one rate limit. The apps' network stays IPv4: the scan app
    # must not start fetching over IPv6 by accident.
    compose = yaml.safe_load(
        (ROOT / "deploy/docker-compose.yml").read_text("utf-8"))
    assert compose["networks"]["edge"]["enable_ipv6"] is True
    assert set(compose["services"]["caddy"]["networks"]) == {
        "default", "edge"}
    assert "networks" not in compose["services"]["pension"]



def test_rate_limit_blocks_after_limit():
    k = "sec-test-ip-1"
    assert all(rate_limit.allow(k, 3, 60) for _ in range(3))
    assert rate_limit.allow(k, 3, 60) is False


def test_a_full_map_does_not_switch_the_limit_off(monkeypatch):
    # With no room to count a new visitor, letting them through would
    # let anyone who fills the map remove the limit for all.
    monkeypatch.setattr(rate_limit, "_hits", defaultdict(deque))
    monkeypatch.setattr(rate_limit, "_MAX_KEYS", 2)
    assert rate_limit.allow("a", 2, 60) and rate_limit.allow("b", 2, 60)
    assert rate_limit.allow("new", 2, 60) is False
    assert rate_limit.allow("a", 2, 60) is True     # known: still counted
    assert len(rate_limit._hits) == 2


def test_a_failed_pdf_review_logs_no_provider_text(monkeypatch, caplog):
    # The provider's message can repeat the prompt, which holds the
    # visitor's figures.
    class Refused(Exception):
        status_code = 402

    def client(**kwargs):
        raise Refused("salary 54321 for account acme")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(ai_review.ai_budget, "try_consume",
                        lambda *a, **kw: True)
    monkeypatch.setitem(sys.modules, "openai",
                        types.SimpleNamespace(OpenAI=client))
    with caplog.at_level("WARNING"):
        assert ai_review.generate_review({}, "en") is None
    assert "Refused" in caplog.text and "402" in caplog.text
    assert "54321" not in caplog.text and "acme" not in caplog.text


def test_rate_limit_window_resets(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: clock[0])
    k = "sec-test-ip-2"
    assert rate_limit.allow(k, 1, 10) is True
    assert rate_limit.allow(k, 1, 10) is False
    clock[0] += 11
    assert rate_limit.allow(k, 1, 10) is True         # window rolled
