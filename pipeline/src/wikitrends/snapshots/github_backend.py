"""GitHub Releases snapshot backend (REST API over httpx).

Limits [docs, verified 2026-12-24]: up to 1,000 assets per release, each under 2 GiB, no limit on
total release size or bandwidth. Requires a token with ``contents: write`` for publishing; reads
of a public repository work with a read-only token.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from wikitrends.errors import SnapshotNotFoundError, StorageError, UpstreamError
from wikitrends.snapshots.local_backend import GITHUB_MAX_ASSET_BYTES, GITHUB_MAX_ASSETS
from wikitrends.snapshots.models import AssetInfo, ReleaseInfo

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
API_VERSION = "2026-03-10"
_RETRY_STATUS = {429, 500, 502, 503, 504}
_PAGE = 100
_STREAM_CHUNK = 1 << 20
_HTTP_OK = 200
_HTTP_NOT_FOUND = 404
_HTTP_FORBIDDEN = 403
_HTTP_REDIRECT = {301, 302, 303, 307, 308}


class GitHubReleaseBackend:
    max_asset_bytes = GITHUB_MAX_ASSET_BYTES
    max_assets_per_release = GITHUB_MAX_ASSETS

    def __init__(
        self,
        repo: str,
        token: str | None,
        *,
        user_agent: str,
        transport: httpx.BaseTransport | None = None,
        max_attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.repo = repo
        self._token = token
        self._max_attempts = max_attempts
        self._sleep = sleep
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": user_agent,
        }
        self._client = httpx.Client(
            headers=headers, timeout=httpx.Timeout(60.0, read=300.0), transport=transport
        )
        # Separate client without auth for following download redirects to blob storage.
        self._anon = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=httpx.Timeout(60.0, read=300.0),
            transport=transport,
        )
        self._asset_cache: dict[str, list[AssetInfo]] = {}

    def close(self) -> None:
        self._client.close()
        self._anon.close()

    # -- HTTP --------------------------------------------------------------------------------
    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    def _request(
        self,
        method: str,
        url: str,
        *,
        ok: tuple[int, ...] = (200, 201, 204),
        allow_404: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        headers = {**self._auth(), **kwargs.pop("headers", {})}
        content_factory: Callable[[], Iterator[bytes]] | None = kwargs.pop("content_factory", None)
        last: httpx.Response | None = None
        for attempt in range(1, self._max_attempts + 1):
            if content_factory is not None:
                kwargs["content"] = content_factory()  # fresh stream for every attempt
            try:
                resp = self._client.request(method, url, headers=headers, **kwargs)
            except httpx.TransportError as exc:
                if attempt == self._max_attempts:
                    raise UpstreamError(f"GitHub {method} {url} failed: {exc}") from exc
                self._sleep(min(2**attempt, 30))
                continue
            if resp.status_code in ok or (allow_404 and resp.status_code == _HTTP_NOT_FOUND):
                return resp
            last = resp
            retryable = resp.status_code in _RETRY_STATUS or (
                resp.status_code == _HTTP_FORBIDDEN and "retry-after" in resp.headers
            )
            if not retryable or attempt == self._max_attempts:
                break
            self._sleep(_retry_delay(resp, attempt))
        assert last is not None  # noqa: S101 - loop always sets it before breaking
        raise UpstreamError(f"GitHub {method} {url} -> HTTP {last.status_code}: {last.text[:300]}")

    def _paginate(self, url: str) -> Iterator[dict[str, Any]]:
        """Follow GitHub's ``Link: <...>; rel="next"`` pagination."""
        next_url: str | None = url
        params: dict[str, Any] | None = {"per_page": _PAGE}
        while next_url is not None:
            resp = self._request("GET", next_url, params=params)
            items = resp.json()
            if not isinstance(items, list):
                raise UpstreamError(f"unexpected response from {next_url}")
            yield from items
            next_link = resp.links.get("next")
            next_url = next_link.get("url") if next_link else None
            params = None  # the next URL already carries the query string

    # -- protocol --------------------------------------------------------------------------
    def list_releases(self) -> list[ReleaseInfo]:
        return [_release(r) for r in self._paginate(f"{API}/repos/{self.repo}/releases")]

    def get_release_by_tag(self, tag: str) -> ReleaseInfo | None:
        resp = self._request(
            "GET", f"{API}/repos/{self.repo}/releases/tags/{quote(tag)}", allow_404=True
        )
        return None if resp.status_code == _HTTP_NOT_FOUND else _release(resp.json())

    def create_release(self, tag: str, name: str, body: str) -> ReleaseInfo:
        resp = self._request(
            "POST",
            f"{API}/repos/{self.repo}/releases",
            json={
                "tag_name": tag,
                "name": name,
                "body": body,
                "draft": True,
                "prerelease": False,
                "make_latest": "false",
            },
        )
        return _release(resp.json())

    def update_release(
        self,
        release: ReleaseInfo,
        *,
        body: str | None = None,
        draft: bool | None = None,
        prerelease: bool | None = None,
    ) -> ReleaseInfo:
        payload: dict[str, Any] = {}
        if body is not None:
            payload["body"] = body
        if draft is not None:
            payload["draft"] = draft
        if prerelease is not None:
            payload["prerelease"] = prerelease
            if prerelease:
                payload["make_latest"] = "false"
        resp = self._request(
            "PATCH", f"{API}/repos/{self.repo}/releases/{release.id}", json=payload
        )
        return _release(resp.json())

    def delete_release(self, release: ReleaseInfo) -> None:
        self._request("DELETE", f"{API}/repos/{self.repo}/releases/{release.id}", allow_404=True)
        # Deleting a release keeps its git tag; remove it so tags do not accumulate.
        self._request(
            "DELETE",
            f"{API}/repos/{self.repo}/git/refs/tags/{quote(release.tag)}",
            allow_404=True,
            ok=(204, 422),
        )
        self._asset_cache.pop(release.id, None)

    def list_assets(self, release: ReleaseInfo) -> list[AssetInfo]:
        assets = [
            AssetInfo(id=str(a["id"]), name=a["name"], size=a["size"], digest=a.get("digest"))
            for a in self._paginate(f"{API}/repos/{self.repo}/releases/{release.id}/assets")
            if a.get("state", "uploaded") == "uploaded"
        ]
        self._asset_cache[release.id] = assets
        return assets

    def _asset(self, release: ReleaseInfo, name: str) -> AssetInfo:
        """Find an asset by name, using the cached listing first and refreshing once on a miss."""
        cached = self._asset_cache.get(release.id)
        if cached is not None:
            match = next((a for a in cached if a.name == name), None)
            if match is not None:
                return match
        match = next((a for a in self.list_assets(release) if a.name == name), None)
        if match is None:
            raise SnapshotNotFoundError(f"asset not found: {release.tag}/{name}")
        return match

    def upload_asset(self, release: ReleaseInfo, name: str, path: Path) -> AssetInfo:
        size = path.stat().st_size
        if size > self.max_asset_bytes:
            raise StorageError(f"{path} is {size} bytes; GitHub assets must be under 2 GiB")
        url = f"{UPLOADS}/repos/{self.repo}/releases/{release.id}/assets"
        resp = self._request(
            "POST",
            url,
            params={"name": name},
            headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)},
            content_factory=lambda: _iter_file(path),
        )
        a = resp.json()
        info = AssetInfo(id=str(a["id"]), name=a["name"], size=a["size"], digest=a.get("digest"))
        if info.name != name:
            raise StorageError(f"GitHub renamed asset {name!r} to {info.name!r}")
        self._asset_cache.setdefault(release.id, []).append(info)
        return info

    def download_asset(self, release: ReleaseInfo, name: str, dest: Path) -> None:
        asset = self._asset(release, name)
        url = f"{API}/repos/{self.repo}/releases/assets/{asset.id}"
        headers = {**self._auth(), "Accept": "application/octet-stream"}
        with self._client.stream("GET", url, headers=headers, follow_redirects=False) as resp:
            if resp.status_code in _HTTP_REDIRECT:
                location = resp.headers.get("location")
                if not location:
                    raise UpstreamError(f"redirect without location for asset {name}")
                # Follow without the Authorization header (different host).
                with self._anon.stream("GET", location, follow_redirects=True) as blob:
                    _stream_to(blob, dest)
                return
            _stream_to(resp, dest)

    def delete_asset(self, release: ReleaseInfo, name: str) -> None:
        asset = self._asset(release, name)
        self._request(
            "DELETE", f"{API}/repos/{self.repo}/releases/assets/{asset.id}", allow_404=True
        )
        cached = self._asset_cache.get(release.id)
        if cached is not None:
            self._asset_cache[release.id] = [a for a in cached if a.name != name]


def _iter_file(path: Path) -> Iterator[bytes]:
    with path.open("rb") as fh:
        while chunk := fh.read(_STREAM_CHUNK):
            yield chunk


def _stream_to(resp: httpx.Response, dest: Path) -> None:
    if resp.status_code != _HTTP_OK:
        resp.read()
        raise UpstreamError(f"asset download -> HTTP {resp.status_code}")
    with dest.open("wb") as fh:
        for chunk in resp.iter_bytes(_STREAM_CHUNK):
            fh.write(chunk)


def _retry_delay(resp: httpx.Response, attempt: int) -> float:
    header = resp.headers.get("retry-after")
    if header and header.isdigit():
        return min(float(header), 300.0)
    return float(min(2**attempt, 60))


def _release(data: dict[str, Any]) -> ReleaseInfo:
    return ReleaseInfo(
        id=str(data["id"]),
        tag=data["tag_name"],
        draft=bool(data.get("draft")),
        prerelease=bool(data.get("prerelease")),
        body=data.get("body") or "",
        created_at=data.get("created_at"),
    )
