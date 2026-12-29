"""Synthetic scenarios only. No Wikimedia response captures or network fallback."""

from collections import deque
from datetime import date, timedelta
from urllib.parse import unquote

import httpx


class FakeWikimedia:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.queue: deque[httpx.Response] = deque()
        self.dump = b"synthetic"
        self.cuts: deque[int] = deque()
        self.transport = httpx.MockTransport(self.handle)

    def error(self, status: int, text: str = "synthetic failure") -> None:
        self.queue.append(httpx.Response(status, text=text))

    def handle(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        if self.queue:
            return self.queue.popleft()
        params = req.url.params
        path = req.url.raw_path.split(b"?")[0].decode()
        if req.url.host == "dumps.wikimedia.org":
            total = len(self.dump)
            headers = {"Content-Length": str(total)}
            if req.method == "HEAD":
                return httpx.Response(200, headers=headers)
            start = int(req.headers.get("Range", "bytes=0-")[6:-1])
            if start:
                headers.update(
                    {
                        "Content-Length": str(total - start),
                        "Content-Range": f"bytes {start}-{total - 1}/{total}",
                    }
                )
            end = self.cuts.popleft() if self.cuts else total
            return httpx.Response(
                206 if start else 200, content=self.dump[start:end], headers=headers
            )
        if req.url.host == "query.wikidata.org":
            return httpx.Response(
                200,
                json={
                    "results": {
                        "bindings": [{"item": {"value": "http://www.wikidata.org/entity/Q1"}}]
                    }
                },
            )
        if params.get("action") == "wbgetentities":
            return httpx.Response(
                200,
                json={
                    "success": 1,
                    "entities": {
                        q: {
                            "id": q,
                            "labels": {"en": {"language": "en", "value": "Meta Platforms"}},
                            "claims": {
                                "P31": [
                                    {
                                        "type": "statement",
                                        "mainsnak": {
                                            "snaktype": "value",
                                            "property": "P31",
                                            "datavalue": {
                                                "type": "wikibase-entityid",
                                                "value": {"id": "Q4830453"},
                                            },
                                        },
                                    }
                                ]
                            },
                            "sitelinks": {"enwiki": {"title": "Meta_Platforms"}},
                        }
                        for q in params["ids"].split("|")
                    },
                },
            )
        if params.get("meta") == "siteinfo":
            return httpx.Response(
                200,
                json={
                    "batchcomplete": True,
                    "query": {
                        "namespaces": {
                            "0": {"id": 0, "name": "", "case": "first-letter"},
                            "1": {"id": 1, "name": "Talk"},
                        },
                        "namespacealiases": [{"id": 1, "alias": "Discussion"}],
                    },
                },
            )
        if params.get("action") == "query":
            pages = [
                {
                    "pageid": i,
                    "ns": 0,
                    "title": t.replace("_", " "),
                    "pageprops": {"wikibase_item": f"Q{i}"},
                }
                for i, t in enumerate(params.get("titles", "Meta_Platforms").split("|"), 1)
            ]
            payload: dict[str, object] = {
                "batchcomplete": True,
                "query": {
                    "normalized": [
                        {"from": t, "to": t.replace("_", " "), "fromencoded": False}
                        for t in params.get("titles", "Meta_Platforms").split("|")
                        if "_" in t
                    ],
                    "pages": pages,
                },
            }
            if "redirects" in params.get("prop", ""):
                pages[0]["redirects"] = [
                    {"ns": 0, "title": "Facebook,_Inc." if "rdcontinue" not in params else "Meta"}
                ]
                if "rdcontinue" not in params:
                    payload["continue"] = {"continue": "||", "rdcontinue": "next"}
            return httpx.Response(200, json=payload)
        kind, project, access, *parts = path.split("/pageviews/")[1].split("/")
        if kind == "top":
            y, m, d = parts
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "project": project,
                            "access": access,
                            "year": y,
                            "month": m,
                            "day": d,
                            "articles": [{"article": "東京", "views": 100, "rank": 1}],
                        }
                    ]
                },
            )
        assert kind in ("per-article", "aggregate")
        agent = parts[0]
        title = unquote(parts[1]) if kind == "per-article" else ""
        first = {
            "Meta_Platforms": "2021-10-28",
            "Wuthering_Waves": "2024-03-29",
            "Facebook,_Inc.": "2015-07-01",
        }
        day = max(
            date.fromisoformat(parts[-2][:8]), date.fromisoformat(first.get(title, "2015-07-01"))
        )
        end = date.fromisoformat(parts[-1][:8])
        items = []
        while day <= end:
            item = {
                "project": project,
                "agent": agent,
                "access": access,
                "granularity": "daily",
                "timestamp": day.strftime("%Y%m%d00"),
                "views": 10 if title else 1000,
            }
            if title:
                item["article"] = title
            items.append(item)
            day += timedelta(days=1)
        return httpx.Response(200, json={"items": items}) if items else httpx.Response(404)
