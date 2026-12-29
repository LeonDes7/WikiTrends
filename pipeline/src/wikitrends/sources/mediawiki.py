"""Action API metadata with per-run siteinfo caching."""

import hashlib
from collections.abc import Sequence
from itertools import batched
from urllib.parse import urlencode

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.errors import UpstreamError
from wikitrends.http import WikimediaClient
from wikitrends.sources import contracts as c
from wikitrends.sources.pageviews_api import fetch


def digest(values: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(sorted(values)).encode()).hexdigest()[:16]


class Metadata:
    def __init__(self, client: WikimediaClient, writer: BronzeWriter) -> None:
        self.client = client
        self.writer = writer
        self.sites: dict[str, c.Site] = {}

    def _query(self, project: str, kind: str, params: dict[str, str]) -> object:
        args = {"action": "query", "format": "json", "formatversion": "2", **params}
        url = f"https://{project}.org/w/api.php?" + urlencode(args)
        model = c.SiteInfo if kind == "siteinfo" else c.ActionResponse
        fingerprint = digest(params["titles"].split("|")) if kind == "resolve" else digest([url])
        record = fetch(
            self.client,
            self.writer,
            source="mediawiki",
            project=project,
            url=url,
            key=f"mediawiki|{project}|{kind}|{fingerprint}",
            validate=model.model_validate,
        )
        if record.outcome != "stored":
            raise UpstreamError(f"metadata {kind}: {record.outcome}")
        return record.body

    def resolve(self, project: str, titles: Sequence[str]) -> list[c.Page]:
        result: list[c.Page] = []
        for group in batched(sorted(set(titles)), 50):
            body = self._query(
                project,
                "resolve",
                {
                    "titles": "|".join(group),
                    "redirects": "1",
                    "prop": "pageprops|info",
                    "ppprop": "wikibase_item",
                },
            )
            pages = c.ActionResponse.model_validate(body).query.pages
            result.extend(pages.values() if isinstance(pages, dict) else pages)
        return result

    def redirects_to(self, project: str, title: str) -> list[str]:
        args = {"titles": title, "prop": "redirects", "rdnamespace": "0", "rdlimit": "max"}
        seen: set[str] = set()
        titles: set[str] = set()
        while True:
            payload = c.ActionResponse.model_validate(self._query(project, "redirects", args))
            pages = payload.query.pages
            for page in pages.values() if isinstance(pages, dict) else pages:
                titles.update(
                    str(r["title"]).replace(" ", "_")
                    for r in page.redirects or []
                    if r.get("ns") == 0
                )
            if not payload.continuation:
                return sorted(titles)
            token = urlencode(sorted(payload.continuation.items()))
            if token in seen:
                raise UpstreamError("repeated continuation")
            seen.add(token)
            args.update(payload.continuation)

    def namespaces(self, project: str) -> set[str]:
        if project not in self.sites:
            data = self._query(
                project, "siteinfo", {"meta": "siteinfo", "siprop": "namespaces|namespacealiases"}
            )
            self.sites[project] = c.SiteInfo.model_validate(data).query
        site = self.sites[project]
        return {
            str(r[k])
            for r in [*site.namespaces.values(), *site.namespacealiases]
            if r.get("id") != 0
            for k in ("canonical", "name", "alias", "*")
            if r.get(k)
        }
