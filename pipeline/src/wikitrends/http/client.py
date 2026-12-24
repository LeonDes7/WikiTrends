"""The single entry point for Wikimedia HTTP traffic (Spec 02, Requirement 1).

Every request: compliant User-Agent, per-host pacing (concurrency 1), session-wide slowdown on
429/503, ``Retry-After`` support, exponential backoff with jitter, a per-run request budget, and
an optional on-disk cache for immutable keys. Error bodies may be plain text (observed for 429).
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from wikitrends.config import Settings
from wikitrends.errors import UpstreamError, WikiTrendsError
from wikitrends.http.cache import ResponseCache
from wikitrends.http.limiter import HostLimiter
from wikitrends.http.retry import Action, backoff_s, classify, parse_retry_after
from wikitrends.logs import get_logger, log_event
from wikitrends.ops.metrics import incr

_log = get_logger("http")
_PENALTY_S = 600.0


class BudgetExhaustedError(WikiTrendsError):
    """The run's request budget is used up. Callers persist progress and stop cleanly."""

    exit_code = 0  # type: ignore[assignment]  # not a failure (Requirement 1.7)


@dataclass(frozen=True)
class Result:
    """Outcome of one logical request after retries."""

    url: str
    action: Action  # STORE, NO_DATA or FAIL
    status: int | None
    body: bytes
    attempts: int
    from_cache: bool = False

    @property
    def ok(self) -> bool:
        return self.action is Action.STORE

    def json(self) -> object:
        import json  # noqa: PLC0415

        return json.loads(self.body)


class WikimediaClient:
    def __init__(
        self,
        settings: Settings,
        *,
        budget: int | None = None,
        cache: ResponseCache | None = None,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.user_agent = settings.user_agent_string()  # refuses to run without a contact
        self._rpm = settings.http.requests_per_minute
        self._max_attempts = settings.http.max_retries + 1
        self._budget = budget
        self._cache = cache
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()  # noqa: S311 - jitter only
        self._limiters: dict[str, HostLimiter] = {}
        self.requests_sent = 0
        self._client = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            timeout=settings.http.timeout_s,
            transport=transport,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> WikimediaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def limiter(self, host: str) -> HostLimiter:
        if host not in self._limiters:
            self._limiters[host] = HostLimiter(
                self._rpm, recovery_s=_PENALTY_S, clock=self._clock, sleep=self._sleep
            )
        return self._limiters[host]

    @property
    def budget_remaining(self) -> int | None:
        return None if self._budget is None else self._budget - self.requests_sent

    def get(self, url: str, *, immutable: bool = False) -> Result:
        if immutable and self._cache is not None:
            hit = self._cache.get(url)
            if hit is not None:
                incr("http_cache_hits")
                return Result(url, classify(hit.status, False), hit.status, hit.body, 0, True)

        host = urlsplit(url).hostname or ""
        limiter = self.limiter(host)
        attempt = 0
        while True:
            attempt += 1
            if self._budget is not None and self.requests_sent >= self._budget:
                raise BudgetExhaustedError(f"request budget of {self._budget} exhausted")
            limiter.acquire()
            self.requests_sent += 1
            incr("http_requests")
            t0 = self._clock()
            try:
                resp = self._client.get(url)
            except httpx.TransportError as exc:
                incr("http_transport_errors")
                if attempt >= self._max_attempts:
                    raise UpstreamError(
                        f"GET {url} failed after {attempt} attempts: {exc}"
                    ) from exc
                self._sleep(backoff_s(attempt, self._rng))
                continue

            incr("http_bytes_downloaded", len(resp.content))
            retry_after = parse_retry_after(resp.headers.get("retry-after"))
            action = classify(resp.status_code, retry_after is not None)
            log_event(
                _log,
                "http_response",
                level=logging.DEBUG,
                host=host,
                status=resp.status_code,
                attempt=attempt,
                ms=round((self._clock() - t0) * 1000),
            )

            if action in (Action.STORE, Action.NO_DATA, Action.FAIL):
                if action is Action.STORE and immutable and self._cache is not None:
                    self._cache.put(url, resp.status_code, resp.content)
                if action is not Action.STORE:
                    incr(f"http_{action.value}")
                return Result(url, action, resp.status_code, resp.content, attempt)

            incr(f"http_status_{resp.status_code}")
            limiter.penalize(retry_after)
            log_event(
                _log,
                "http_rate_limited" if resp.status_code in (429, 503) else "http_server_error",
                level=logging.WARNING,
                host=host,
                status=resp.status_code,
                retry_after_s=retry_after,
                attempt=attempt,
                rate_factor=round(limiter.factor(), 3),
            )
            if attempt >= self._max_attempts:
                raise UpstreamError(
                    f"GET {url} -> HTTP {resp.status_code} after {attempt} attempts: "
                    f"{resp.text[:200]}"
                )
            if retry_after is None:
                self._sleep(backoff_s(attempt, self._rng))
            else:
                self._sleep(self._rng.uniform(0, 1.0))  # jitter on top of the limiter hold
