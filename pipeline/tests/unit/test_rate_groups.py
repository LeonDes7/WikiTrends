import pytest
from pydantic import ValidationError

from wikitrends.config import RateGroups
from wikitrends.errors import ConfigError


def test_host_boundaries() -> None:
    groups = RateGroups()
    assert groups.resolve("EN.wikipedia.org") == "wikimedia_api"
    assert groups.resolve("dumps.wikimedia.org") == "wikimedia_dumps"
    for bad in ("boguswikimedia.org", "wikimedia.org.invalid", ""):
        with pytest.raises(ConfigError):
            groups.resolve(bad)


@pytest.mark.parametrize("hosts", [(), ("wikimedia.org",), (".bad",), ("x", "x")])
def test_bad_groups(hosts: tuple[str, ...]) -> None:
    with pytest.raises(ValidationError):
        RateGroups(wikimedia_dumps=hosts)
