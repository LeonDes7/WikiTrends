"""In-memory fake of the GitHub Releases REST API for tests (served via ``httpx.MockTransport``).

Models the behaviours the backend depends on: drafts are hidden from ``releases/tags/{tag}``,
pagination, asset ``state`` and ``digest``, asset-name sanitizing, downloads answered with a 302
to a different host, tags left behind after deleting a release, and injectable failures.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

BLOB_HOST = "objects.githubusercontent.example"
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


@dataclass
class FakeAsset:
    id: int
    name: str
    content: bytes
    state: str = "uploaded"


@dataclass
class FakeRelease:
    id: int
    tag_name: str
    name: str
    body: str
    draft: bool
    prerelease: bool
    created_at: str
    assets: dict[int, FakeAsset] = field(default_factory=dict)

    def json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tag_name": self.tag_name,
            "name": self.name,
            "body": self.body,
            "draft": self.draft,
            "prerelease": self.prerelease,
            "created_at": self.created_at,
        }


@dataclass
class Failure:
    method: str
    path_contains: str
    status: int
    times: int = 1
    headers: dict[str, str] = field(default_factory=dict)


class FakeGitHub:
    def __init__(self, repo: str = "owner/wikitrends", page_size_cap: int = 100) -> None:
        self.repo = repo
        self.releases: dict[int, FakeRelease] = {}
        self.tags: set[str] = set()
        self.failures: list[Failure] = []
        self.requests: list[tuple[str, str]] = []
        self.auth_leaks: list[str] = []
        self.truncate_uploads = False
        self._ids = itertools.count(1000)
        self._page_cap = page_size_cap

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    # -- helpers -------------------------------------------------------------------------
    def _fail(self, request: httpx.Request) -> httpx.Response | None:
        for f in self.failures:
            if f.times > 0 and request.method == f.method and f.path_contains in request.url.path:
                f.times -= 1
                return httpx.Response(f.status, headers=f.headers, text="injected failure")
        return None

    def _asset_json(self, a: FakeAsset) -> dict[str, Any]:
        return {
            "id": a.id,
            "name": a.name,
            "size": len(a.content),
            "state": a.state,
            "digest": f"sha256:{hashlib.sha256(a.content).hexdigest()}",
        }

    def _page(self, items: list[Any], request: httpx.Request) -> httpx.Response:
        q = parse_qs(urlparse(str(request.url)).query)
        per_page = min(int(q.get("per_page", ["30"])[0]), self._page_cap)
        page = int(q.get("page", ["1"])[0])
        headers = {}
        if page * per_page < len(items):
            nxt = request.url.copy_merge_params({"page": page + 1, "per_page": per_page})
            headers["link"] = f'<{nxt}>; rel="next"'
        return httpx.Response(
            200, json=items[(page - 1) * per_page : page * per_page], headers=headers
        )

    def _find_asset(self, asset_id: int) -> tuple[FakeRelease, FakeAsset] | None:
        for r in self.releases.values():
            if asset_id in r.assets:
                return r, r.assets[asset_id]
        return None

    # -- router --------------------------------------------------------------------------
    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request.method, str(request.url)))
        host, path, method = request.url.host, request.url.path, request.method

        if host == BLOB_HOST:
            if "authorization" in request.headers:
                self.auth_leaks.append(str(request.url))
            found = self._find_asset(int(path.rsplit("/", 1)[-1]))
            return httpx.Response(200, content=found[1].content) if found else httpx.Response(404)

        if failure := self._fail(request):
            return failure
        if method != "GET" and "authorization" not in request.headers:
            return httpx.Response(401, json={"message": "Requires authentication"})

        base = f"/repos/{self.repo}"
        if host == "uploads.github.com":
            m = re.fullmatch(rf"{base}/releases/(\d+)/assets", path)
            if m and method == "POST":
                release = self.releases.get(int(m.group(1)))
                if release is None:
                    return httpx.Response(404)
                name = _SAFE.sub(".", parse_qs(urlparse(str(request.url)).query)["name"][0])
                if any(a.name == name for a in release.assets.values()):
                    return httpx.Response(422, json={"message": "already_exists"})
                content = request.read()
                if self.truncate_uploads:
                    content = content[:-1]
                asset = FakeAsset(next(self._ids), name, content)
                release.assets[asset.id] = asset
                return httpx.Response(201, json=self._asset_json(asset))
            return httpx.Response(404)

        if path == f"{base}/releases" and method == "GET":
            ordered = sorted(self.releases.values(), key=lambda r: r.id, reverse=True)
            return self._page([r.json() for r in ordered], request)
        if path == f"{base}/releases" and method == "POST":
            data = json.loads(request.content)
            if any(r.tag_name == data["tag_name"] for r in self.releases.values()):
                return httpx.Response(422, json={"message": "already_exists"})
            release = FakeRelease(
                id=next(self._ids),
                tag_name=data["tag_name"],
                name=data["name"],
                body=data.get("body", ""),
                draft=bool(data.get("draft")),
                prerelease=bool(data.get("prerelease")),
                created_at=datetime.now(UTC).isoformat(),
            )
            self.releases[release.id] = release
            if not release.draft:
                self.tags.add(release.tag_name)
            return httpx.Response(201, json=release.json())
        if m := re.fullmatch(rf"{base}/releases/tags/(.+)", path):
            for r in self.releases.values():
                if r.tag_name == m.group(1) and not r.draft:
                    return httpx.Response(200, json=r.json())
            return httpx.Response(404)
        if m := re.fullmatch(rf"{base}/releases/assets/(\d+)", path):
            found = self._find_asset(int(m.group(1)))
            if found is None:
                return httpx.Response(404)
            if method == "DELETE":
                del found[0].assets[found[1].id]
                return httpx.Response(204)
            if request.headers.get("accept") == "application/octet-stream":
                return httpx.Response(
                    302, headers={"location": f"https://{BLOB_HOST}/blob/{found[1].id}"}
                )
            return httpx.Response(200, json=self._asset_json(found[1]))
        if m := re.fullmatch(rf"{base}/releases/(\d+)/assets", path):
            release = self.releases.get(int(m.group(1)))
            if release is None:
                return httpx.Response(404)
            return self._page([self._asset_json(a) for a in release.assets.values()], request)
        if m := re.fullmatch(rf"{base}/releases/(\d+)", path):
            release = self.releases.get(int(m.group(1)))
            if release is None:
                return httpx.Response(404)
            if method == "DELETE":
                del self.releases[release.id]
                return httpx.Response(204)
            if method == "PATCH":
                data = json.loads(request.content)
                for k in ("body", "draft", "prerelease"):
                    if k in data:
                        setattr(release, k, data[k])
                if not release.draft:
                    self.tags.add(release.tag_name)
                return httpx.Response(200, json=release.json())
        if (m := re.fullmatch(rf"{base}/git/refs/tags/(.+)", path)) and method == "DELETE":
            if m.group(1) not in self.tags:
                return httpx.Response(422, json={"message": "Reference does not exist"})
            self.tags.discard(m.group(1))
            return httpx.Response(204)
        return httpx.Response(404, json={"message": f"fake: no route {method} {path}"})
