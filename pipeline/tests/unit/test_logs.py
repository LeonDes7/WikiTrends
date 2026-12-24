from __future__ import annotations

import io
import json

from wikitrends.logs import (
    REDACTED,
    configure_logging,
    get_logger,
    log_event,
    redact,
    register_secret,
    set_run_id,
    step,
)


def capture() -> tuple[io.StringIO, list[dict[str, object]]]:
    buf = io.StringIO()
    configure_logging("DEBUG", stream=buf)
    return buf, []


def lines(buf: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in buf.getvalue().splitlines()]


def test_json_shape_with_run_and_step() -> None:
    buf, _ = capture()
    set_run_id("20261224T070000Z-abcdef")
    with step("ingest"):
        log_event(get_logger("x"), "fetched", rows=3)
    log_event(get_logger("x"), "done")
    first, second = lines(buf)
    assert first["run_id"] == "20261224T070000Z-abcdef"
    assert first["step"] == "ingest" and first["event"] == "fetched" and first["rows"] == 3
    assert first["level"] == "info" and str(first["ts"]).endswith("+00:00")
    assert second["step"] is None


def test_secret_keys_are_redacted() -> None:
    buf, _ = capture()
    log_event(
        get_logger(), "req", headers={"Authorization": "Bearer abc", "Accept": "json"}, api_key="k"
    )
    (rec,) = lines(buf)
    assert rec["headers"] == {"Authorization": REDACTED, "Accept": "json"}
    assert rec["api_key"] == REDACTED


def test_registered_secret_values_are_redacted_everywhere() -> None:
    buf, _ = capture()
    register_secret("ghs_tokenvalue123")
    log_event(get_logger(), "url was https://x/?t=ghs_tokenvalue123", detail=["ghs_tokenvalue123"])
    raw = buf.getvalue()
    assert "ghs_tokenvalue123" not in raw
    assert REDACTED in raw


def test_short_values_are_not_registered() -> None:
    register_secret("abc")
    assert redact("abc abc") == "abc abc"


def test_exceptions_are_included() -> None:
    buf, _ = capture()
    try:
        raise ValueError("boom")
    except ValueError:
        get_logger().exception("failed")
    (rec,) = lines(buf)
    assert "ValueError: boom" in str(rec["exc"])
