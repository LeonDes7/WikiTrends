"""Entity batches and discovery queries routed through the shared client."""

from collections.abc import Sequence
from itertools import batched
from urllib.parse import urlencode

from pydantic import BaseModel

from wikitrends.errors import UpstreamError
from wikitrends.sources.contracts import Entities, Entity
from wikitrends.sources.mediawiki import Metadata, digest
from wikitrends.sources.pageviews_api import fetch


class Bindings(BaseModel):
    bindings: list[dict[str, dict[str, str]]]


class Response(BaseModel):
    results: Bindings


def entities(meta: Metadata, qids: Sequence[str], projects: Sequence[str]) -> list[Entity]:
    result = []
    for group in batched(sorted(set(qids)), 50):
        url = "https://www.wikidata.org/w/api.php?" + urlencode(
            {
                "action": "wbgetentities",
                "format": "json",
                "ids": "|".join(group),
                "languages": "en",
                "props": "labels|descriptions|claims|sitelinks",
                "sitefilter": "|".join(p.replace(".wikipedia", "wiki") for p in projects),
            }
        )
        record = fetch(
            meta.client,
            meta.writer,
            source="wikidata",
            project=None,
            url=url,
            key="wikidata|" + digest(group),
            validate=Entities.model_validate,
        )
        if record.outcome != "stored":
            raise UpstreamError("invalid entity response")
        for entity in Entities.model_validate(record.body).entities.values():
            entity.claims = {
                k: v
                for k, v in entity.claims.items()
                if k in {"P31", "P279", "P577", "P570", "P571"}
            }
            result.append(entity)
    return result


def wdqs(meta: Metadata, query: str) -> list[dict[str, dict[str, str]]]:
    url = "https://query.wikidata.org/sparql?" + urlencode({"query": query, "format": "json"})
    record = fetch(
        meta.client,
        meta.writer,
        source="wikidata",
        project=None,
        url=url,
        key="wdqs|" + digest([query]),
        validate=Response.model_validate,
    )
    if record.outcome != "stored":
        raise UpstreamError("invalid query response")
    return Response.model_validate(record.body).results.bindings
