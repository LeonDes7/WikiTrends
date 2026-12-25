from wikitrends.ingest.seeding import _seed_query


def test_sitelink_range_precedes_class_join() -> None:
    query = _seed_query("en.wikipedia", "Q5", 70, min_sitelinks=150)
    assert " ".join(query.split()) == (
        "SELECT DISTINCT ?item ?count WHERE { "
        "?item wikibase:sitelinks ?count . hint:Prior hint:rangeSafe true . "
        "FILTER(?count >= 150) ?item wdt:P31 wd:Q5 . "
        "?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/> . "
        "} ORDER BY DESC(?count) ?item LIMIT 70"
    )


def test_unfiltered_seed_query() -> None:
    query = _seed_query("en.wikipedia", "Q349", 70)
    assert "?item wdt:P31 wd:Q349; wikibase:sitelinks ?count ." in query
    assert "hint:" not in query
    assert "FILTER" not in query
