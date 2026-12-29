"""Stream complete daily dumps with bounded memory. Only selected rows leave scratch."""

import bz2
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from http import HTTPStatus
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TextIO

import duckdb

from wikitrends.config import IngestSettings
from wikitrends.errors import DataQualityError
from wikitrends.http.client import Download, DownloadNotFoundError, WikimediaClient
from wikitrends.ops.metrics import incr
from wikitrends.sources.contracts import DumpProvenance
from wikitrends.sources.titles import is_main_namespace, title_key

BASE = "https://dumps.wikimedia.org/other/pageview_complete"
BLOCK = 1 << 18
WITH_ID = 6
WITHOUT_ID = 5
ACCESS = {"desktop", "mobile-web", "mobile-app"}


def url(day: date) -> str:
    return f"{BASE}/{day:%Y/%Y-%m}/pageviews-{day:%Y%m%d}-user.bz2"


def probe_latest(client: WikimediaClient, guess: date) -> date | None:
    day = guess
    for _ in range(4):
        result = client.head(url(day), logical_key=f"dump_daily|{day}", source="dump_daily")
        if result.ok:
            return day
        if result.status != HTTPStatus.NOT_FOUND:
            raise DataQualityError("unexpected probe response")
        day -= timedelta(days=1)
    return None


@contextmanager
def download_day(
    client: WikimediaClient, day: date, expected: str | None = None
) -> Iterator[Download | None]:
    with TemporaryDirectory() as root:
        try:
            result = client.download(
                url(day), Path(root) / "day.bz2", logical_key=f"dump_daily|{day}"
            )
        except DownloadNotFoundError:
            yield None
            return
        if expected and result.sha256 != expected:
            raise DataQualityError("checksum_mismatch")
        yield result


def decompress(path: Path) -> Iterator[bytes]:
    decoder = None
    with path.open("rb") as src:
        while chunk := src.read(BLOCK):
            while chunk or (decoder and not decoder.eof and not decoder.needs_input):
                if decoder is None or decoder.eof:
                    decoder = bz2.BZ2Decompressor()
                try:
                    data = decoder.decompress(chunk, max_length=BLOCK)
                except OSError as exc:
                    raise DataQualityError("corrupt_file") from exc
                if data:
                    yield data
                chunk = decoder.unused_data
    if not decoder or not decoder.eof:
        raise DataQualityError("corrupt_file")


def lines(path: Path) -> Iterator[bytes]:
    pending = b""
    for chunk in decompress(path):
        pieces = (pending + chunk).split(b"\n")
        pending = pieces.pop()
        yield from pieces
    if pending:
        yield pending


@dataclass(frozen=True)
class Row:
    project: str
    title: str
    page_id: int | None
    access: str
    views: int
    hourly: list[int]


def parse(raw: bytes) -> Row:
    parts = raw.decode().split()
    if len(parts) == WITHOUT_ID:
        parts.insert(2, "null")
    if len(parts) != WITH_ID:
        raise ValueError("field count")
    project, title, page, access, total, encoded = parts
    if (
        access not in ACCESS
        or not total.isdecimal()
        or not re.fullmatch(r"(?:[A-X][0-9]+)+", encoded)
    ):
        raise ValueError("malformed row")
    hours = [0] * 24
    seen = set()
    for letter, count in re.findall(r"([A-X])([0-9]+)", encoded):
        if letter in seen:
            raise ValueError("duplicate hour")
        seen.add(letter)
        hours[ord(letter) - 65] = int(count)
    return Row(project, title, None if page == "null" else int(page), access, int(total), hours)


@dataclass
class Counts:
    rows_project_total: int = 0
    rows_malformed: int = 0
    rows_bad_utf8: int = 0
    rows_hourly_mismatch: int = 0
    views_user_total: int = 0
    dropped: int = 0


def stage(path: Path, project: str, out: TextIO, case_rule: str, namespaces: set[str]) -> Counts:
    stats = Counts()
    prefix = project.encode() + b" "
    for raw in lines(path):
        if not raw.startswith(prefix):
            continue
        stats.rows_project_total += 1
        try:
            r = parse(raw)
        except UnicodeDecodeError:
            stats.rows_bad_utf8 += 1
            continue
        except ValueError:
            stats.rows_malformed += 1
            continue
        stats.views_user_total += r.views
        if sum(r.hourly) != r.views:
            stats.rows_hourly_mismatch += 1
        key = title_key(project, r.title, case_rule)
        fields = [
            r.title,
            key,
            str(r.page_id or ""),
            r.access,
            str(r.views),
            str(r.hourly),
            str(is_main_namespace(key, namespaces)),
        ]
        out.write("\t".join(fields) + "\n")
    return stats


SQL = """
with totals as (
 select title_key,sum(daily_total) as views from raw where main_namespace group by title_key
), ranked as (
 select title_key,row_number() over(order by views desc,title_key) as rank_all_access
 from totals qualify rank_all_access <= ?
)
select 1::integer schema_version, ?::varchar project, ?::date as date, raw.*,
case when tracked.title_key is null then 'top_n' when rank_all_access is null then 'tracked'
else 'both' end selected_by, rank_all_access
from raw left join ranked using (title_key) left join tracked using (title_key)
where rank_all_access is not null or tracked.title_key is not null
order by raw.title_key,access_method,title_raw,page_id,daily_total,hourly
"""


def extract_day(
    download: Download,
    day: date,
    project: str,
    tracked: set[str],
    dest: Path,
    *,
    settings: IngestSettings,
    run_id: str,
    namespaces: set[str],
    case_rule: str = "first-letter",
) -> tuple[DumpProvenance, Counts]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as folder:
        path = Path(folder) / "stage.tsv"
        target = Path(folder) / "stage.parquet"
        with path.open("w", encoding="utf-8", newline="") as f:
            stats = stage(download.path, project, f, case_rule, namespaces)
        with duckdb.connect(
            config={
                "threads": 1,
                "memory_limit": f"{settings.max_memory_mb * 3 // 4}MB",
                "temp_directory": folder,
            }
        ) as db:
            db.execute("""create table raw(title_raw varchar,title_key varchar,page_id bigint,
              access_method varchar,daily_total bigint,hourly integer[24],
              main_namespace boolean)""")
            if path.stat().st_size:
                db.execute(
                    """insert into raw select * from read_csv(?, delim='\t',quote='',escape='',
                header=false,auto_detect=false,columns={'title_raw':'VARCHAR','title_key':'VARCHAR',
                'page_id':'BIGINT','access_method':'VARCHAR','daily_total':'BIGINT',
                'hourly':'INTEGER[24]','main_namespace':'BOOLEAN'})""",
                    [str(path)],
                )
            db.execute(
                "create table tracked as select unnest(?::varchar[]) title_key", [sorted(tracked)]
            )
            db.sql(SQL, params=[settings.dump_top_n, project, day]).write_parquet(
                str(target), compression="zstd"
            )
            selected = db.execute("select count(*) from read_parquet(?)", [str(target)]).fetchone()
            count = int(selected[0]) if selected else 0
            stats.dropped = stats.rows_project_total - count
            incr("rows_extracted", count)
        target.replace(dest)
    return DumpProvenance(
        url=url(day),
        bytes=download.bytes,
        sha256=download.sha256,
        last_modified=download.last_modified,
        content_length=download.content_length,
        parser_version="1",
        run_id=run_id,
        rows_project_total=stats.rows_project_total,
        rows_malformed=stats.rows_malformed,
        rows_bad_utf8=stats.rows_bad_utf8,
        rows_hourly_mismatch=stats.rows_hourly_mismatch,
        views_user_total=stats.views_user_total,
    ), stats
