"""Synthetic fixtures for weekly integration tests. Never contacts an upstream."""

from collections import Counter
from datetime import date

import httpx


class Weekly:
    def __init__(self, size: int = 900):
        self.size = size
        self.responses: dict[str, list[int]] = {}
        self.calls: Counter[str] = Counter()

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        key = "action" if path.endswith("api.php") else "-".join(path.split("/")[-3:])
        self.calls[key] += 1
        codes = self.responses.get(key)
        code = codes.pop(0) if codes else 200
        if not code:
            return httpx.Response(200, json={"items": []})
        if code != 200:
            return httpx.Response(code, headers={"Retry-After": "2"})
        if key == "action":
            titles = req.url.params["titles"].split("|")
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": [{"title": t, "ns": 0, "pageid": int(t[1:])} for t in titles]
                    }
                },
            )
        d = date.fromisoformat(key)
        rows = [{"article": f"T{i}", "views": 1001 - i, "rank": i} for i in range(1, self.size + 1)]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "year": str(d.year),
                        "month": f"{d:%m}",
                        "day": f"{d:%d}",
                        "project": "en.wikipedia",
                        "access": "all-access",
                        "articles": rows,
                    }
                ]
            },
        )
