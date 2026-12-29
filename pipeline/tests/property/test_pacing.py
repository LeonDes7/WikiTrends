import httpx
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.unit.test_http import FakeTime

from wikitrends.config import HttpSettings, Settings, UserAgentSettings
from wikitrends.http.client import WikimediaClient


@settings(max_examples=100, deadline=None)
@given(
    st.integers(1, 150),
    st.lists(
        st.tuples(
            st.sampled_from(["wikimedia.org", "en.wikipedia.org", "query.wikidata.org"]),
            st.booleans(),
        ),
        min_size=1,
        max_size=25,
    ),
)
def test_property_1_group_pacing(rpm: int, events: list[tuple[str, bool]]) -> None:
    fake = FakeTime()
    config = Settings(
        user_agent=UserAgentSettings(contact="https://example.org"),
        http=HttpSettings(requests_per_minute=rpm),
    )
    with WikimediaClient(
        config,
        transport=httpx.MockTransport(lambda _: httpx.Response(200)),
        clock=fake.clock,
        sleep=fake.sleep,
    ) as client:
        shared = client.limiter("wikimedia.org")
        assert client.limiter("dumps.wikimedia.org") is not shared
        starts: list[float] = []
        for host, penalty in events * (rpm // len(events) + 2):
            limiter = client.limiter(host)
            assert limiter is shared
            limiter.acquire()
            starts.append(fake.now)
            if len(starts) > rpm:
                assert fake.now - starts[-rpm - 1] >= 60 - 1e-8
            if penalty:
                limiter.penalize(5)
