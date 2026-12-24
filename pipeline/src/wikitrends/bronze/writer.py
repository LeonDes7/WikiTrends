"""Buffered raw records. The index becomes durable only after the batches."""

import gzip
from collections import defaultdict
from datetime import date
from pathlib import Path

from wikitrends.bronze.index import BronzeIndex, IndexRow, index_key
from wikitrends.config import IngestSettings
from wikitrends.errors import StorageError
from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import incr
from wikitrends.sources.contracts import DumpProvenance, SourceRecord

MAX_FILES = 200


class BronzeWriter:
    def __init__(
        self,
        lake: LocalLake,
        run_id: str,
        settings: IngestSettings,
        index: BronzeIndex | None = None,
    ) -> None:
        self.lake = lake
        self.run_id = run_id
        self.index = index or BronzeIndex(lake)
        self.limit = settings.batch_max_records
        self.pending: dict[str, list[SourceRecord]] = defaultdict(list)
        self.written: list[str] = []
        self.new: set[str] = set()
        self.seq = 0

    def _reserve(self, *keys: str) -> None:
        incoming = {k for k in keys if not self.lake.exists(k)}
        if len(self.new | incoming) > MAX_FILES:
            raise StorageError("bronze file budget exceeded")
        self.new.update(incoming)

    def add(self, record: SourceRecord) -> None:
        prefix = f"bronze/{record.source}"
        if record.outcome == "contract_violation":
            prefix = f"bronze/rejected/{record.source}/run={self.run_id}"
        elif record.project:
            prefix += f"/project={record.project}"
        self.pending[prefix].append(record)
        if len(self.pending[prefix]) >= self.limit:
            self._roll(prefix)

    def _roll(self, prefix: str) -> None:
        records = self.pending[prefix]
        if not records:
            return
        while True:
            self.seq += 1
            key = f"{prefix}/batch={self.run_id}-{self.seq:06}.ndjson.gz"
            if not self.lake.exists(key):
                break
        self._reserve(
            key, *(index_key(r.source, r.project) for r in records if r.outcome == "stored")
        )
        body = gzip.compress(
            b"".join(r.model_dump_json().encode() + b"\n" for r in records), mtime=0
        )
        self.lake.write_bytes(key, body)
        self.written.append(key)
        incr("bronze_files_written")
        incr("bronze_bytes_written", len(body))
        rows = [
            IndexRow(
                r.source, r.project, r.logical_key, r.outcome, key, n, r.run_id, r.requested_at
            )
            for n, r in enumerate(records, 1)
            if r.outcome == "stored"
        ]
        self.index.update(rows)
        incr("keys_stored", len(rows))
        records.clear()

    def write_extract(
        self, project: str, day: date, parquet: Path, provenance: DumpProvenance
    ) -> None:
        root = f"bronze/dump_daily/project={project}/date={day.isoformat()}"
        extract, meta = root + "/extract.parquet", root + "/_source.json"
        self._reserve(extract, meta)
        old = self.lake.read_bytes(meta) if self.lake.exists(meta) else None
        self.lake.write_bytes(meta, provenance.model_dump_json().encode())
        try:
            self.lake.write_file(extract, parquet)
        except BaseException:
            if old is None:
                self.lake.path(meta).unlink(missing_ok=True)
            else:
                self.lake.write_bytes(meta, old)
            raise
        self.written.extend([extract, meta])
        incr("bronze_files_written", 2)
        incr("bronze_bytes_written", parquet.stat().st_size + self.lake.path(meta).stat().st_size)

    def flush(self) -> list[str]:
        for prefix in sorted(self.pending):
            self._roll(prefix)
        self.written.extend(sorted(self.index.dirty))
        self.index.save()
        result, self.written = self.written, []
        return result
