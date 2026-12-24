"""Validate bronze before handing typed staging relations to dbt."""

import gzip
import zlib
from datetime import date
from pathlib import Path
from urllib.parse import quote

import duckdb

from wikitrends.config import Settings
from wikitrends.errors import ConfigError, StorageError
from wikitrends.ingest.decision import primary
from wikitrends.lake.table import read_table, write_table
from wikitrends.sources import contracts as c
from wikitrends.warehouse.slugs import assign_slugs

SLUGS = "state/slugs.parquet"


def observations(root: Path, project: str, agent: str, target: Path) -> None:
    with duckdb.connect() as db:
        db.execute("""create table raw(title varchar,date date,views bigint,
                    requested_at timestamptz,run_id varchar)""")
        for path in sorted((root / "bronze/pageviews_api").rglob("*.ndjson.gz")):
            if not path.name.startswith(("month=", "batch=")):
                continue
            with gzip.open(path) as stream:
                for line in stream:
                    record = c.SourceRecord.model_validate_json(line)
                    if record.source != "pageviews_api":
                        raise ValueError("wrong source")
                    if record.outcome != "stored":
                        continue
                    src, p, a, title, start, end = record.logical_key.split("|")
                    if src != record.source or p != record.project or not title:
                        raise ValueError("invalid logical key")
                    data = c.history(
                        record.body,
                        p,
                        title,
                        a,
                        start=date.fromisoformat(start),
                        end=date.fromisoformat(end),
                    )
                    if (p, a) == (project, agent):
                        db.execute(
                            "insert into raw select ?,unnest(?),unnest(?),?,?",
                            [
                                title,
                                [x.day for x in data.items],
                                [x.views for x in data.items],
                                record.requested_at,
                                record.run_id,
                            ],
                        )
        db.table("raw").write_parquet(str(target))


def prepare(settings: Settings, stage: Path) -> None:
    if primary(settings.resolve_path(Path("config/source_decision.yaml"))) == "dump_daily":
        raise ConfigError("dump silver is unsupported in v1")
    root = settings.lake_root
    project = settings.ingest.projects[0]
    try:
        paths = sorted((root / "bronze/seeds").glob("run=*/candidates.parquet"))
        rows = [r for r in read_table(paths[-1]) if r[1] == project] if paths else []
        if not rows:
            raise ConfigError("seed the project before transform")
        existing = root / SLUGS
        saved = read_table(existing) if existing.exists() else []
        prior = {str(q): str(s) for q, s in saved}
        if len(prior) != len(saved):
            raise StorageError("duplicate persisted slug assignment")
        slugs = assign_slugs(prior, {str(r[2]): str(r[3]) for r in rows})
        topics = []
        for row in rows:
            version, _, qid, title, category, _, _, former, _ = row
            if version != 1 or not isinstance(title, str) or not isinstance(former, list):
                raise StorageError("invalid seed")
            topics.append(
                (
                    qid,
                    slugs[str(qid)],
                    title,
                    category,
                    sorted(set(former) - {title}),
                    "https://en.wikipedia.org/wiki/" + quote(title),
                )
            )
        observations(root, project, settings.ingest.agent, stage / "raw.parquet")
        write_table(
            stage / "topics.parquet",
            "qid varchar,slug varchar,title varchar,category varchar,former_titles varchar[],"
            "wiki_url varchar",
            topics,
        )
        write_table(stage / SLUGS, "qid varchar,slug varchar", sorted(slugs.items()))
    except (OSError, EOFError, zlib.error, ValueError, TypeError, IndexError, duckdb.Error) as exc:
        raise StorageError(f"invalid warehouse inputs: {exc}") from exc
