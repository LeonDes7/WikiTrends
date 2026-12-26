from itertools import batched

from wikitrends.errors import UpstreamError
from wikitrends.sources.contracts import ActionResponse
from wikitrends.sources.mediawiki import Metadata

from .clean import key
from .collect import Source
from .settings import PROFILE, PROJECT

type Cache = dict[str, tuple[int, str]]


class Resolver(Metadata):
    def batch(self, titles: tuple[str, ...]) -> Cache:
        raw = self._query(PROJECT, "resolve", {"titles": "|".join(titles), "redirects": "1"})
        data = ActionResponse.model_validate(raw).query
        pages = data.pages.values() if isinstance(data.pages, dict) else data.pages
        found = {
            key(p.title): (p.pageid, p.title)
            for p in pages
            if p.pageid and not p.missing and p.ns == 0
        }
        redirects = {key(r["from"]): key(r["to"]) for r in data.redirects}
        redirects.update(
            {key(n.original): key(n.to) for n in data.normalized if key(n.original) != key(n.to)}
        )
        matches: Cache = {}
        for title in titles:
            target = title
            seen: set[str] = set()
            while target in redirects and target not in seen:
                seen.add(target)
                target = redirects[target]
            if target in found:
                matches[title] = found[target]
        return matches


def resolve(source: Source, titles: list[str], cache: Cache) -> None:
    resolver = Resolver(source.client, source.writer)
    retries: int = PROFILE.resolution_retry_per_week
    for i, batch in enumerate(batched(sorted(set(titles) - cache.keys()), 50)):
        if i >= PROFILE.resolution_base_per_week:
            break
        while source.counts.resolution_requests < PROFILE.backfill_resolution_cap:
            source.tick()
            before = source.client.requests_sent
            try:
                cache.update(resolver.batch(batch))
                break
            except (UpstreamError, ValueError, KeyError):
                if not retries:
                    break
                retries -= 1
            finally:
                source.counts.resolution_requests += source.client.requests_sent - before
