"""GitHub-specific behaviour not covered by the shared contract suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes.fake_github import Failure, FakeGitHub
from wikitrends.errors import StorageError, UpstreamError
from wikitrends.snapshots.github_backend import GitHubReleaseBackend


def backend(
    fake: FakeGitHub, sleeps: list[float] | None = None, token: str | None = "ghs_x"
) -> GitHubReleaseBackend:
    record = sleeps if sleeps is not None else []
    return GitHubReleaseBackend(
        fake.repo, token, user_agent="t", transport=fake.transport(), sleep=record.append
    )


def test_download_follows_redirect_without_leaking_token(
    fake_github: FakeGitHub, tmp_path: Path
) -> None:
    gh = backend(fake_github)
    release = gh.create_release("lake-x", "x", "")
    src = tmp_path / "src.bin"
    src.write_bytes(b"payload")
    gh.upload_asset(release, "a.blob", src)
    dest = tmp_path / "out.bin"
    gh.download_asset(release, "a.blob", dest)
    assert dest.read_bytes() == b"payload"
    assert fake_github.auth_leaks == []


def test_retries_honor_retry_after_then_succeed(fake_github: FakeGitHub) -> None:
    sleeps: list[float] = []
    fake_github.failures.append(
        Failure("GET", "/releases", 429, times=2, headers={"retry-after": "7"})
    )
    assert backend(fake_github, sleeps).list_releases() == []
    assert sleeps == [7.0, 7.0]


def test_secondary_rate_limit_403_with_retry_after_is_retried(fake_github: FakeGitHub) -> None:
    sleeps: list[float] = []
    fake_github.failures.append(
        Failure("GET", "/releases", 403, times=1, headers={"retry-after": "3"})
    )
    backend(fake_github, sleeps).list_releases()
    assert sleeps == [3.0]


def test_non_retryable_error_fails_fast(fake_github: FakeGitHub) -> None:
    sleeps: list[float] = []
    fake_github.failures.append(Failure("POST", "/releases", 422, times=1))
    with pytest.raises(UpstreamError, match="422"):
        backend(fake_github, sleeps).create_release("lake-x", "x", "")
    assert sleeps == []


def test_retried_upload_resends_full_content(fake_github: FakeGitHub, tmp_path: Path) -> None:
    gh = backend(fake_github)
    release = gh.create_release("lake-x", "x", "")
    fake_github.failures.append(Failure("POST", "/assets", 502, times=1))
    src = tmp_path / "f.bin"
    src.write_bytes(b"0123456789" * 1000)
    info = gh.upload_asset(release, "f.blob", src)
    assert info.size == 10_000


def test_renamed_asset_is_detected(fake_github: FakeGitHub, tmp_path: Path) -> None:
    gh = backend(fake_github)
    release = gh.create_release("lake-x", "x", "")
    src = tmp_path / "f.bin"
    src.write_bytes(b"x")
    with pytest.raises(StorageError, match="renamed"):
        gh.upload_asset(release, "month=2024-01", src)


def test_pagination_follows_link_headers() -> None:
    fake = FakeGitHub(page_size_cap=2)  # server returns fewer items per page than requested
    gh = backend(fake)
    for i in range(5):
        gh.create_release(f"lake-{i}", "x", "")
    assert sorted(r.tag for r in gh.list_releases()) == [f"lake-{i}" for i in range(5)]
    assert (
        sum(1 for m, u in fake.requests if m == "GET" and u.split("?")[0].endswith("/releases"))
        == 3
    )


def test_delete_release_also_deletes_tag(fake_github: FakeGitHub) -> None:
    gh = backend(fake_github)
    release = gh.create_release("lake-x", "x", "")
    gh.update_release(release, draft=False)
    assert "lake-x" in fake_github.tags
    gh.delete_release(release)
    assert "lake-x" not in fake_github.tags
    assert gh.list_releases() == []


def test_writes_require_a_token(fake_github: FakeGitHub) -> None:
    with pytest.raises(UpstreamError, match="401"):
        backend(fake_github, token=None).create_release("lake-x", "x", "")
