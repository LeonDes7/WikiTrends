"""OD-12-11 and Property 28. Only local, synthetic releases are used."""

import sys
from pathlib import Path

import pytest

from tests.fakes.fake_github import FakeGitHub
from tests.fakes.weekly import Weekly
from tests.test_weekly import START, execute
from tests.test_weekly_replay import hashes
from wikitrends.errors import IntegrityError, SnapshotNotFoundError, StorageError
from wikitrends.lake.local import LocalLake
from wikitrends.snapshots.store import SnapshotStore
from wikitrends.weekly.operations import WeeklyReleases
from wikitrends.weekly.restore import main, restore
from wikitrends.weekly.settings import store


def publish(root):
    fake = Weekly(3)
    fake.responses[str(START)] = [404] * 3
    execute(root, fake, refresh=True, revise=True)
    return store(root).latest_valid()


@pytest.mark.parametrize(
    "tag",
    [
        "lake-20261225T045839Z-f85fba",
        "latest",
        "",
        "v2lake-",
        "v2lake-../bad",
        "v2lake-x\n",
        "v2lake-x;echo",
    ],
)
def test_reject_before_network(tag, monkeypatch, tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(sys, "argv", ["restore", "--id", tag, "--output", str(output)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert not list(output.iterdir())


def test_cli_only_reads_after_fixture_publication(tmp_path, monkeypatch, capsys):
    github = FakeGitHub()
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", github.repo)
    backend = WeeklyReleases(
        github.repo, "fixture", user_agent="fixture", transport=github.transport()
    )
    remote = SnapshotStore(backend, tag_prefix="v2lake-")
    execute(tmp_path, Weekly(), "weekly", destination=remote)
    tag = remote.latest_valid().release.tag
    github.requests.clear()
    monkeypatch.setattr("wikitrends.weekly.restore.WeeklyReleases", lambda *args, **kwargs: backend)
    monkeypatch.setattr(sys, "argv", ["restore", "--id", tag, "--output", str(tmp_path)])
    assert main() == 0
    assert capsys.readouterr().out.strip() == str(tmp_path / tag)
    assert (tmp_path / tag / "export/meta/weeks.json").is_file()
    assert github.requests and {method for method, _ in github.requests} == {"GET"}


def test_pinned_restore_and_offline_rollback(tmp_path):
    target = store(tmp_path)
    good = publish(tmp_path)
    newer = publish(tmp_path)
    assert target.latest_valid() == newer
    before = hashes(LocalLake(restore(target, good.release.tag, tmp_path)))
    manifest = target.read_manifest(good)
    assert before == {f.path: f.sha256 for f in manifest.files}
    assert hashes(LocalLake(restore(target, newer.release.tag, tmp_path))) != before
    assert target.latest_valid() == newer
    with pytest.raises(FileExistsError):
        restore(target, good.release.tag, tmp_path)
    assert target.rollback(good.snapshot_id) == [newer.snapshot_id]
    assert target.latest_valid().snapshot_id == good.snapshot_id
    after = LocalLake(tmp_path / "after")
    target.restore(after)
    assert hashes(after) == before
    parent = tmp_path / "fresh"
    parent.mkdir()
    with pytest.raises(StorageError):
        restore(target, newer.release.tag, parent)
    assert not list(parent.iterdir())


@pytest.mark.parametrize("truncate", [True, False])
def test_corrupt_blob_is_never_promoted(tmp_path, truncate):
    target = store(tmp_path)
    info = publish(tmp_path)
    entry = target.read_manifest(info).files[-1]
    asset = (
        tmp_path
        / "v2-snapshots"
        / "releases"
        / info.release.tag
        / "assets"
        / (entry.sha256 + ".blob")
    )
    data = asset.read_bytes()
    asset.write_bytes(data[:-1] if truncate else bytes([data[0] ^ 1]) + data[1:])
    with pytest.raises(IntegrityError):
        restore(target, info.release.tag, tmp_path)
    assert not (tmp_path / info.release.tag).exists()


def test_missing_or_wrong_store(tmp_path: Path):
    tag = "v2lake-20261226T000000Z-aabbcc"
    target = store(tmp_path)
    with pytest.raises(SnapshotNotFoundError):
        restore(target, tag, tmp_path)
    with pytest.raises(ValueError):
        restore(SnapshotStore(target.backend), tag, tmp_path)
