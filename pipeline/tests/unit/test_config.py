from __future__ import annotations

from pathlib import Path

import pytest

from wikitrends import __version__
from wikitrends.config import (
    HARD_MAX_REQUESTS_PER_MINUTE,
    SnapshotBackendKind,
    load_settings,
    resolve_config_path,
)
from wikitrends.errors import ConfigError

REPO_CONFIG = Path(__file__).resolve().parents[3] / "config" / "pipeline.yaml"


def write(tmp_path: Path, text: str) -> Path:
    cfg = tmp_path / "config" / "pipeline.yaml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text, encoding="utf-8")
    return cfg


def test_repository_config_is_valid() -> None:
    s = load_settings(REPO_CONFIG)
    assert s.http.requests_per_minute == 60
    assert s.snapshots.backend is SnapshotBackendKind.LOCAL
    assert s.lake_root == (REPO_CONFIG.parent.parent / ".lake").resolve()


def test_defaults_without_a_file() -> None:
    s = load_settings()
    assert s.user_agent.contact is None
    assert s.retention.keep_daily_days == 14


def test_env_overrides_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = write(tmp_path, "http:\n  requests_per_minute: 30\nuser_agent:\n  client: X\n")
    monkeypatch.setenv("WIKITRENDS_HTTP__REQUESTS_PER_MINUTE", "45")
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", "https://github.com/o/wikitrends")
    s = load_settings(cfg)
    assert s.http.requests_per_minute == 45
    assert s.user_agent.client == "X"  # deep merge keeps YAML values that env does not set
    assert s.user_agent.contact == "https://github.com/o/wikitrends"


def test_config_path_found_from_subdirectory(tmp_path: Path) -> None:
    cfg = write(tmp_path, "{}\n")
    sub = tmp_path / "pipeline" / "src"
    sub.mkdir(parents=True)
    assert resolve_config_path(cwd=sub) == cfg


def test_wikitrends_config_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = write(tmp_path, "lake:\n  root: data\n")
    monkeypatch.setenv("WIKITRENDS_CONFIG", str(cfg))
    s = load_settings()
    assert s.lake_root == (tmp_path / "data").resolve()


@pytest.mark.parametrize(
    ("yaml_text", "key"),
    [
        (
            f"http:\n  requests_per_minute: {HARD_MAX_REQUESTS_PER_MINUTE + 1}\n",
            "http.requests_per_minute",
        ),
        ("http:\n  concurrency: 9\n", "http.concurrency"),
        ("unknown_section: 1\n", "unknown_section"),
        ("http:\n  typo_key: 1\n", "http.typo_key"),
        ("user_agent:\n  contact: http://insecure.example\n", "user_agent"),
        ("snapshots:\n  backend: github_release\n", "snapshots"),
        ("snapshots:\n  backend: s3\n", "snapshots.backend"),
    ],
)
def test_invalid_values_name_the_key(tmp_path: Path, yaml_text: str, key: str) -> None:
    with pytest.raises(ConfigError, match=key.replace(".", r"\.")):
        load_settings(write(tmp_path, yaml_text))


def test_secrets_are_rejected_in_yaml(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="secrets"):
        load_settings(write(tmp_path, "github_token: abc\n"))


@pytest.mark.parametrize("text", ["- a\n- b\n", "a: [unclosed\n"])
def test_malformed_yaml(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(write(tmp_path, text))


def test_missing_explicit_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "nope.yaml")


def test_user_agent_requires_contact() -> None:
    s = load_settings()
    with pytest.raises(ConfigError, match="WIKITRENDS_USER_AGENT__CONTACT"):
        s.user_agent_string()


@pytest.mark.parametrize("contact", ["https://github.com/o/wikitrends", "bot@example.org"])
def test_user_agent_format(monkeypatch: pytest.MonkeyPatch, contact: str) -> None:
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", contact)
    ua = load_settings().user_agent_string(library_version="1.2.3")
    assert ua == f"WikiTrends/{__version__} ({contact}) httpx/1.2.3"


def test_github_token_is_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_supersecretvalue")
    s = load_settings()
    dumped = s.public_dump()
    assert dumped["github_token"] == "set"
    assert "ghs_supersecretvalue" not in str(dumped)
    assert "ghs_supersecretvalue" not in repr(s)
    assert (
        s.github_token is not None and s.github_token.get_secret_value() == "ghs_supersecretvalue"
    )


def test_dotenv_file_is_read_and_real_env_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = write(tmp_path, "http:\n  requests_per_minute: 30\n")
    (tmp_path / ".env").write_text(
        "WIKITRENDS_USER_AGENT__CONTACT=https://github.com/o/wikitrends\n"
        "WIKITRENDS_HTTP__REQUESTS_PER_MINUTE=40\n"
        "GITHUB_TOKEN=ghs_from_dotenv_file\n",
        encoding="utf-8",
    )
    s = load_settings(cfg)
    assert s.user_agent.contact == "https://github.com/o/wikitrends"
    assert s.http.requests_per_minute == 40  # .env beats YAML
    assert s.github_token is not None
    assert s.github_token.get_secret_value() == "ghs_from_dotenv_file"
    monkeypatch.setenv("WIKITRENDS_HTTP__REQUESTS_PER_MINUTE", "50")
    assert load_settings(cfg).http.requests_per_minute == 50  # real env beats .env


def test_github_release_backend_accepts_valid_repo(tmp_path: Path) -> None:
    cfg = write(
        tmp_path, "snapshots:\n  backend: github_release\n  github_repo: owner/wikitrends\n"
    )
    assert load_settings(cfg).snapshots.github_repo == "owner/wikitrends"
