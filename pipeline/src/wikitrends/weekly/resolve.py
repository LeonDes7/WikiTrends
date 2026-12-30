from itertools import batched

from wikitrends.errors import UpstreamError
from wikitrends.sources.contracts import ActionResponse
from wikitrends.sources.mediawiki import Metadata

from .clean import key
from .collect import RATE_LIMIT, Source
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
        retry = False
        limited = False
        while source.counts.resolution_requests < PROFILE.backfill_resolution_cap:
            source.tick()
            before = source.client.requests_sent
            retrying = retry
            try:
                cache.update(resolver.batch(batch))
                break
            except (UpstreamError, ValueError, KeyError):
                if not retries:
                    break
                retries -= 1
                retry = True
            finally:
                sent = source.client.requests_sent - before
                source.counts.resolution_requests += sent
                if sent:
                    source.counts.resolution_retries += int(retrying)
                    source.counts.rate_limit_retries += int(retrying and limited)
                    for request in source.client.request_log[-sent:]:
                        source.counts.response(request.status)
                        limited = request.status == RATE_LIMIT
