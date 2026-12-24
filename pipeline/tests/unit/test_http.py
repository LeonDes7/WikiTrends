"""Wikimedia HTTP client: pacing, retries, Retry-After, budget, cache (no network, no sleeps)."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from wikitrends.config import load_settings
from wikitrends.errors import ConfigError, UpstreamError
from wikitrends.http.cache import ResponseCache
from wikitrends.http.client import BudgetExhaustedError, WikimediaClient
from wikitrends.http.limiter import HostLimiter
from wikitrends.http.retry import (
    MAX_BACKOFF_S,
    MAX_RETRY_AFTER_S,
    Action,
    backoff_s,
    classify,
    parse_retry_after,
)

URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/X/daily/20250101/20250107"


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.now += s


@pytest.fixture
def ft() -> FakeTime:
    return FakeTime()


@pytest.fixture
def contact(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", "https://github.com/LeonDes7/WikiTrends")


def make_client(
    ft: FakeTime, responses: list[httpx.Response | Exception], **kw: object
) -> tuple[WikimediaClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client = WikimediaClient(
        load_settings(),
        transport=httpx.MockTransport(handler),
        clock=ft.clock,
        sleep=ft.sleep,
        rng=random.Random(0),
        **kw,  # type: ignore[arg-type]
    )
    return client, seen


# -- retry policy ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("status", "has_ra", "action"),
    [
        (200, False, Action.STORE),
        (404, False, Action.NO_DATA),
        (429, True, Action.RETRY_AFTER),
        (429, False, Action.BACKOFF),
        (503, True, Action.RETRY_AFTER),
        (500, False, Action.BACKOFF),
        (400, False, Action.FAIL),
        (403, False, Action.FAIL),
    ],
)
def test_classify(status: int, has_ra: bool, action: Action) -> None:
    assert classify(status, has_ra) is action


def test_parse_retry_after_forms() -> None:
    now = datetime(2026, 12, 24, 12, 0, 0, tzinfo=UTC)
    assert parse_retry_after("15") == 15.0
    assert parse_retry_after("Thu, 24 Dec 2026 12:00:30 GMT", now) == 30.0
    assert parse_retry_after("Thu, 24 Dec 2026 11:00:00 GMT", now) == 0.0
    assert parse_retry_after("999999") == MAX_RETRY_AFTER_S
    assert parse_retry_after("soon") is None
    assert parse_retry_after(None) is None


@given(st.integers(min_value=1, max_value=50), st.integers(min_value=0, max_value=10_000))
def test_backoff_bounds(attempt: int, seed: int) -> None:
    value = backoff_s(attempt, random.Random(seed))
    assert 1.0 <= value <= MAX_BACKOFF_S


# -- limiter --------------------------------------------------------------------------------
def test_limiter_paces_requests(ft: FakeTime) -> None:
    lim = HostLimiter(60, clock=ft.clock, sleep=ft.sleep)
    for _ in range(4):
        lim.acquire()
    assert ft.sleeps == [1.0, 1.0, 1.0]  # 60/min -> one per second, first is immediate


def test_penalty_halves_rate_and_recovers_linearly(ft: FakeTime) -> None:
    lim = HostLimiter(60, recovery_s=600, clock=ft.clock, sleep=ft.sleep)
    lim.penalize(retry_after_s=15)
    assert lim.factor() == pytest.approx(0.5)
    assert lim.acquire() == pytest.approx(15.0)  # hold for Retry-After (counts toward recovery)
    ft.now += 285  # 300 s after the penalty
    assert lim.factor() == pytest.approx(0.75)
    ft.now += 300
    assert lim.factor() == 1.0
    lim.penalize()
    lim.penalize()
    lim.penalize()
    assert lim.factor() == pytest.approx(0.125)  # compounding, floored at 1/16


# -- client ---------------------------------------------------------------------------------
def test_requires_contact(ft: FakeTime) -> None:
    with pytest.raises(ConfigError, match="contact"):
        make_client(ft, [])


def test_success_sends_user_agent(ft: FakeTime, contact: None) -> None:
    client, seen = make_client(ft, [httpx.Response(200, json={"items": []})])
    result = client.get(URL)
    assert result.ok and result.attempts == 1 and result.json() == {"items": []}
    ua = seen[0].headers["user-agent"]
    assert ua.startswith("WikiTrends/") and "(https://github.com/LeonDes7/WikiTrends)" in ua


def test_404_is_no_data_without_retry(ft: FakeTime, contact: None) -> None:
    client, seen = make_client(ft, [httpx.Response(404, json={"title": "Not Found"})])
    result = client.get(URL)
    assert result.action is Action.NO_DATA and len(seen) == 1


def test_429_plain_text_with_retry_after_slows_session(ft: FakeTime, contact: None) -> None:
    # Observed in Phase 0: plain-text body, Retry-After: 15.
    client, seen = make_client(
        ft,
        [
            httpx.Response(
                429, headers={"retry-after": "15"}, text="You are making too many requests"
            ),
            httpx.Response(200, json={}),
            httpx.Response(200, json={}),
        ],
    )
    t0 = ft.now
    assert client.get(URL).ok
    assert ft.now - t0 >= 15.0
    assert client.limiter("wikimedia.org").factor() < 1.0
    before = ft.now
    client.get(URL)
    assert ft.now - before >= 1.9  # halved rate: ~2 s between requests instead of 1 s
    assert len(seen) == 3


def test_backoff_then_give_up(ft: FakeTime, contact: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WIKITRENDS_HTTP__MAX_RETRIES", "2")
    client, seen = make_client(ft, [httpx.Response(500)] * 3)
    with pytest.raises(UpstreamError, match="after 3 attempts"):
        client.get(URL)
    assert len(seen) == 3


def test_transport_errors_are_retried(ft: FakeTime, contact: None) -> None:
    client, _ = make_client(ft, [httpx.ConnectError("reset"), httpx.Response(200, json={})])
    assert client.get(URL).attempts == 2


def test_other_4xx_fails_without_retry(ft: FakeTime, contact: None) -> None:
    client, seen = make_client(ft, [httpx.Response(400, text="bad")])
    assert client.get(URL).action is Action.FAIL and len(seen) == 1


def test_budget(ft: FakeTime, contact: None) -> None:
    client, _ = make_client(ft, [httpx.Response(200, json={})] * 3, budget=2)
    client.get(URL)
    client.get(URL)
    assert client.budget_remaining == 0
    with pytest.raises(BudgetExhaustedError):
        client.get(URL)


def test_immutable_cache_prevents_second_request(
    ft: FakeTime, contact: None, tmp_path: Path
) -> None:
    cache = ResponseCache(tmp_path / "cache")
    client, seen = make_client(ft, [httpx.Response(200, json={"v": 1})], cache=cache)
    first = client.get(URL, immutable=True)
    second = client.get(URL, immutable=True)
    assert second.from_cache and second.body == first.body and len(seen) == 1


def test_mutable_requests_bypass_cache(ft: FakeTime, contact: None, tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path / "cache")
    client, seen = make_client(ft, [httpx.Response(200, json={})] * 2, cache=cache)
    client.get(URL)
    client.get(URL)
    assert len(seen) == 2


def test_corrupt_cache_entry_is_a_miss(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    cache.put(URL, 200, b"{}")
    next(tmp_path.rglob("*.json")).write_text("not json")
    assert cache.get(URL) is None
