"""Owner-only smoke checks. Explicit live marker, opt-in and contact are all required."""

import os
from datetime import timedelta

import pytest

from wikitrends.config import load_settings
from wikitrends.http import WikimediaClient
from wikitrends.runctx import utcnow
from wikitrends.sources.dumps import url
from wikitrends.sources.pageviews_api import BASE

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("WIKITRENDS_LIVE") != "1" or not os.getenv("WIKITRENDS_USER_AGENT__CONTACT"),
        reason="requires live opt-in and contact",
    ),
]


def test_live_endpoints() -> None:
    day = utcnow().date() - timedelta(days=3)
    period = f"{day:%Y%m%d}/{day:%Y%m%d}"
    with WikimediaClient(load_settings()) as client:
        for endpoint in [
            f"{BASE}/per-article/en.wikipedia/all-access/user/Earth/daily/{period}",
            f"{BASE}/aggregate/en.wikipedia/all-access/user/daily/{period}",
            f"{BASE}/top/en.wikipedia/all-access/{day:%Y/%m/%d}",
            "https://en.wikipedia.org/w/api.php?action=query&titles=Earth&format=json",
            "https://en.wikipedia.org/w/api.php?action=query&meta=siteinfo&format=json",
            "https://www.wikidata.org/w/api.php?action=wbgetentities&ids=Q2&format=json",
            "https://query.wikidata.org/sparql?query=ASK%20%7B%7D&format=json",
        ]:
            assert client.get(endpoint).ok
        assert client.head(url(day), logical_key="probe", source="dump_daily").ok
