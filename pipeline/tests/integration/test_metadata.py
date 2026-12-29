from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.errors import ConfigError, UpstreamError
from wikitrends.ingest.seeding import material, seed, tracked
from wikitrends.lake.local import LocalLake
from wikitrends.sources.mediawiki import Metadata
from wikitrends.sources.wikidata import entities


def test_metadata(lake: LocalLake, tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        IngestSettings(redirect_share_min=2)
    fake = FakeWikimedia()
    p = "en.wikipedia"
    with downloader(fake.handle) as client:
        meta = Metadata(client, BronzeWriter(lake, client.run_id, IngestSettings()))
        assert meta.namespaces(p) == meta.namespaces(p) == {"Talk", "Discussion"}
        assert len(fake.requests) == 1
        assert len(meta.resolve(p, [str(i) for i in range(51)])) == 51
        assert len(fake.requests) == 3
        assert len(entities(meta, [f"Q{i}" for i in range(51)], [p])) == 51
        assert len(fake.requests) == 5
        (tmp_path / "categories.yaml").write_text(
            "categories: {test: {class: Q5, cap: 1}, b: {class: Q3, cap: 1}}", encoding="utf-8"
        )
        (tmp_path / "topics").mkdir()
        (tmp_path / "topics" / "add.yaml").write_text(
            "add: [{qid: Q2, title: Test}]", encoding="utf-8"
        )
        assert len(seed(meta, p, tmp_path, IngestSettings(use_dumps=True))) == 2
        assert tracked(lake, p) == {"Meta_Platforms", "Test"}
        assert tracked(lake, p, all_redirects=True) == {
            "Test",
            "Meta_Platforms",
            "Facebook,_Inc.",
            "Meta",
        }
        assert material("a", ["b", "c"], Counter(a=99, b=1), 0.01) == ("b",)
        (tmp_path / "topics" / "add.yaml").write_text(
            "verify_sitelinks: true\nadd: [{qid: Q2, title: Test}]", encoding="utf-8"
        )
        with pytest.raises(ConfigError, match="enwiki title for Q2"):
            seed(meta, p, tmp_path, IngestSettings())
        fake.error(400)
        with pytest.raises(UpstreamError):
            meta.resolve(p, ["invalid"])
