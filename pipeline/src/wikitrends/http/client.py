"""The single entry point for Wikimedia HTTP traffic (Spec 02, Requirement 1).

Every request: compliant User-Agent, group pacing (concurrency 1), session-wide slowdown on
429/503, ``Retry-After`` support, exponential backoff with jitter, a per-run request budget, and
an optional on-disk cache for immutable keys. Error bodies may be plain text (observed for 429).
"""

from __future__ import annotations

import hashlib
import logging
import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import urlsplit

import httpx

from wikitrends.config import Settings
from wikitrends.errors import (
    BudgetExhaustedError,
    ConfigError,
    UpstreamError,
)
from wikitrends.http.attempt import RequestLogRow, cacheable
from wikitrends.http.cache import ResponseCache
from wikitrends.http.limiter import HostLimiter
from wikitrends.http.retry import Action, backoff_s, classify, parse_retry_after
from wikitrends.logs import current_run_id, get_logger, log_event
from wikitrends.ops.metrics import incr
from wikitrends.runctx import new_run_id, utcnow

_log = get_logger("http")
__all__ = ["BudgetExhaustedError", "Download", "DownloadNotFoundError", "Result", "WikimediaClient"]

_MAX_RESUMES = 3
_PENALTY_S = 600.0


class DownloadNotFoundError(UpstreamError):
    """The requested dump is not yet published."""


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


@dataclass(frozen=True)
class Download:
    path: Path
    bytes: int
    sha256: str
    last_modified: str | None
    content_length: int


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
        self._cache = cache or ResponseCache(settings.resolve_path(Path(".cache/http")))
        self.request_log: list[RequestLogRow] = []
        self.run_id = current_run_id() or new_run_id()
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()  # noqa: S311 - jitter only
        self.groups = settings.ingest.rate_groups
        self._locks = {key: Lock() for key in self.groups.model_dump()}
        self._budget_lock = Lock()
        self._limiters = {
            key: HostLimiter(self._rpm, recovery_s=_PENALTY_S, clock=self._clock, sleep=self._sleep)
            for key in self._locks
        }
        self.requests_sent = 0
        self._next_wdqs = 0.0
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
        return self._limiters[self.groups.resolve(host)]

    def _reserve(self, limiter: HostLimiter) -> None:
        with self._budget_lock:
            if self._budget is not None and self.requests_sent >= self._budget:
                raise BudgetExhaustedError(f"request budget of {self._budget} exhausted")
            self.requests_sent += 1
        limiter.acquire()
        incr("http_requests")

    @property
    def budget_remaining(self) -> int | None:
        return None if self._budget is None else self._budget - self.requests_sent

    @contextmanager
    def _attempt(self, url: str, key: str, source: str, attempt: int) -> Iterator[RequestLogRow]:
        group = self.groups.resolve(urlsplit(url).hostname or "")
        row = RequestLogRow(
            self.run_id,
            utcnow(),
            group,
            source,
            key,
            url,
            hashlib.sha256(url.encode()).hexdigest(),
            attempt,
        )
        start = self._clock()
        try:
            yield row
        except Exception as exc:
            row.error_class = type(exc).__name__
            row.outcome = "error"
            raise
        finally:
            row.latency_ms = round((self._clock() - start) * 1000)
            self.request_log.append(row)

    def invalidate(self, url: str) -> None:
        """Discard a rejected or superseded response before the next lookup."""
        self._cache.discard(url)

    def get(
        self, url: str, *, immutable: bool = False, logical_key: str = "", source: str = ""
    ) -> Result:
        with self._locks[self.groups.resolve(urlsplit(url).hostname or "")]:
            return self._get(
                url,
                immutable=immutable and cacheable(logical_key, url),
                logical_key=logical_key,
                source=source,
            )

    def _request(self, host: str, method: str, url: str) -> httpx.Response:
        if host == "query.wikidata.org":
            self._sleep(max(0.0, self._next_wdqs - self._clock()))
            self._next_wdqs = self._clock() + 5
            return self._client.request(method, url, timeout=60.0)
        return self._client.request(method, url)

    def _get(
        self,
        url: str,
        *,
        immutable: bool,
        method: str = "GET",
        logical_key: str = "",
        source: str = "",
    ) -> Result:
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
            self._reserve(limiter)
            t0 = self._clock()
            try:
                with self._attempt(url, logical_key, source, attempt) as row:
                    resp = self._request(host, method, url)
                    row.status = resp.status_code
                    row.bytes = len(resp.content)
                    row.outcome = classify(resp.status_code, "retry-after" in resp.headers).value
            except httpx.TransportError as exc:
                incr("http_transport_errors")
                if attempt >= self._max_attempts:
                    raise UpstreamError(
                        f"{method} {url} failed after {attempt} attempts: {exc}"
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
            limiter.penalize(
                5.0 if retry_after is None and resp.status_code in (429, 503) else retry_after
            )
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
                    f"{method} {url} -> HTTP {resp.status_code} after {attempt} attempts: "
                    f"{resp.text[:200]}"
                )
            if retry_after is None:
                self._sleep(backoff_s(attempt, self._rng))
            else:
                self._sleep(self._rng.uniform(0, 1.0))  # jitter on top of the limiter hold

    def head(self, url: str, *, logical_key: str, source: str) -> Result:
        with self._locks[self.groups.resolve(urlsplit(url).hostname or "")]:
            return self._get(
                url, immutable=False, method="HEAD", logical_key=logical_key, source=source
            )

    def download(self, url: str, dest: Path, *, logical_key: str, max_resumes: int = 3) -> Download:
        group = self.groups.resolve(urlsplit(url).hostname or "")
        if not 0 <= max_resumes <= _MAX_RESUMES:
            raise ConfigError("max_resumes must be between zero and three")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._locks[group], TemporaryDirectory(dir=dest.parent) as scratch:
            path = Path(scratch) / "partial"
            result = self._transfer(url, path, logical_key, max_resumes)
            path.replace(dest)
            return Download(
                dest, result.bytes, result.sha256, result.last_modified, result.content_length
            )

    def _retry_download(self, resp: httpx.Response, limiter: HostLimiter, attempt: int) -> bool:
        if resp.status_code == httpx.codes.NOT_FOUND:
            raise DownloadNotFoundError("not_available")
        if resp.status_code != httpx.codes.TOO_MANY_REQUESTS and not resp.is_server_error:
            return False
        hold = parse_retry_after(resp.headers.get("retry-after"))
        limiter.penalize(max(5.0, backoff_s(attempt, self._rng)) if hold is None else hold)
        return True

    def _transfer(self, url: str, path: Path, key: str, resumes: int) -> Download:
        limiter = self.limiter(urlsplit(url).hostname or "")
        offset = 0
        digest = hashlib.sha256()
        total: int | None = None
        modified: str | None = None
        validator: str | None = None
        for attempt in range(1, resumes + 2):
            headers = {"Accept-Encoding": "identity", "Accept": "application/octet-stream"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
                if validator:
                    headers["If-Range"] = validator
            self._reserve(limiter)
            try:
                with (
                    self._attempt(url, key, "dump_daily", attempt) as row,
                    self._client.stream("GET", url, headers=headers) as resp,
                ):
                    row.status = resp.status_code
                    row.outcome = "incomplete_download"
                    if self._retry_download(resp, limiter, attempt):
                        row.outcome = "retry"
                        continue
                    size = _response_length(resp)
                    if resp.status_code == httpx.codes.OK:
                        offset = 0
                        digest = hashlib.sha256()
                        modified = resp.headers.get("last-modified")
                        validator = resp.headers.get("etag") or modified
                        total = size
                    else:
                        _check_range(resp, offset, size, total, validator)
                        if total is None:
                            raise UpstreamError("unexpected partial response")
                    with path.open("ab" if offset else "wb") as output:
                        for chunk in resp.iter_bytes():
                            if offset + len(chunk) > total:
                                raise UpstreamError("incomplete_download: excess bytes")
                            row.bytes += len(chunk)
                            incr("dump_bytes_downloaded", len(chunk))
                            output.write(chunk)
                            digest.update(chunk)
                            offset += len(chunk)
                    if offset == total:
                        row.outcome = "store"
                        return Download(path, offset, digest.hexdigest(), modified, total)
            except httpx.TransportError as exc:
                if attempt == resumes + 1:
                    raise UpstreamError("incomplete_download") from exc
                self._sleep(max(5.0, backoff_s(attempt, self._rng)))
        raise UpstreamError("incomplete_download")


def _check_range(
    resp: httpx.Response, offset: int, size: int, total: int | None, validator: str | None
) -> None:
    expected = f"bytes {offset}-{offset + size - 1}/{total}"
    if total is None or offset + size != total or resp.headers.get("content-range") != expected:
        raise UpstreamError("incomplete_download: invalid Content-Range")
    if (
        validator
        and (resp.headers.get("etag") or resp.headers.get("last-modified") or validator)
        != validator
    ):
        raise UpstreamError("incomplete_download: changed resource")


def _response_length(resp: httpx.Response) -> int:
    if resp.status_code not in (200, 206):
        raise UpstreamError(f"download HTTP {resp.status_code}")
    length = resp.headers.get("content-length", "")
    if not length.isdecimal():
        raise UpstreamError("incomplete_download: missing or invalid Content-Length")
    return int(length)
