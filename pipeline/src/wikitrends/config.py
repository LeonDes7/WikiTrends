"""Pipeline settings: ``config/pipeline.yaml`` overridden by ``WIKITRENDS_*`` environment variables.

Nested keys use ``__``, e.g. ``WIKITRENDS_USER_AGENT__CONTACT``. Secrets are read only from the
environment and are never part of the YAML file or of ``public_dump()``.
"""

from __future__ import annotations

import os
import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from dotenv import dotenv_values
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    SecretStr,
    ValidationError,
    model_validator,
)
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from wikitrends import __version__
from wikitrends.errors import ConfigError

HARD_MAX_REQUESTS_PER_MINUTE = 150
DEFAULT_CONFIG_PATH = Path("config/pipeline.yaml")
CONFIG_PATH_ENV = "WIKITRENDS_CONFIG"

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UserAgentSettings(_Section):
    client: str = "WikiTrends"
    contact: str | None = None

    @model_validator(mode="after")
    def _check_contact(self) -> Self:
        c = self.contact
        if c is not None and not (c.startswith("https://") or _EMAIL.match(c)):
            raise ValueError("user_agent.contact must be an https:// URL or an email address")
        return self


class HttpSettings(_Section):
    requests_per_minute: int = Field(default=60, ge=1, le=HARD_MAX_REQUESTS_PER_MINUTE)
    concurrency: int = Field(default=1, ge=1, le=3)
    timeout_s: float = Field(default=30.0, gt=0, le=300)
    max_retries: int = Field(default=6, ge=0, le=10)


class LakeSettings(_Section):
    root: Path = Path(".lake")


class SnapshotBackendKind(StrEnum):
    LOCAL = "local"
    GITHUB_RELEASE = "github_release"


class SnapshotSettings(_Section):
    backend: SnapshotBackendKind = SnapshotBackendKind.LOCAL
    local_root: Path = Path(".snapshots")
    github_repo: str | None = None
    tag_prefix: str = "lake-"

    @model_validator(mode="after")
    def _check_backend(self) -> Self:
        if self.backend is SnapshotBackendKind.GITHUB_RELEASE and not (
            self.github_repo and _REPO.match(self.github_repo)
        ):
            raise ValueError(
                "snapshots.github_repo must be 'owner/repo' when backend is github_release"
            )
        if not re.fullmatch(r"[a-z0-9-]{1,20}", self.tag_prefix):
            raise ValueError("snapshots.tag_prefix must match [a-z0-9-]{1,20}")
        return self


class RetentionSettings(_Section):
    keep_daily_days: int = Field(default=14, ge=1)
    keep_monthly: int = Field(default=12, ge=0)
    keep_yearly: bool = True
    min_valid: int = Field(default=3, ge=1)
    stale_draft_days: int = Field(default=7, ge=1)


class RateGroups(_Section):
    wikimedia_api: tuple[str, ...] = ("wikimedia.org", "wikipedia.org", "wikidata.org")
    wikimedia_dumps: tuple[str, ...] = ("dumps.wikimedia.org",)

    @model_validator(mode="after")
    def validate_groups(self) -> Self:
        hosts = self.wikimedia_api + self.wikimedia_dumps
        if not self.wikimedia_api or not self.wikimedia_dumps or len(set(hosts)) != len(hosts):
            raise ValueError("rate groups must be nonempty and disjoint")
        if any(not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", host) for host in hosts):
            raise ValueError("invalid rate group host")
        return self

    def resolve(self, host: str) -> str:
        name = host.lower().removesuffix(".")
        for suffix in sorted(self.wikimedia_api + self.wikimedia_dumps, key=len, reverse=True):
            if name == suffix or name.endswith("." + suffix):
                return "wikimedia_dumps" if suffix in self.wikimedia_dumps else "wikimedia_api"
        raise ConfigError(f"unknown Wikimedia host: {host!r}")


class IngestSettings(_Section):
    history_days: int = Field(default=1096, ge=1)
    use_dumps: bool = False
    max_topics: int = Field(default=1000, ge=1)
    discovery: bool = False
    checkpoint_minutes: int = Field(default=30, ge=1)
    max_runtime_minutes: int = Field(default=300, ge=1, lt=360)
    max_catchup_days: int = Field(default=14, ge=1, le=14)
    bronze_dump_retention_days: int = Field(default=30, ge=7)
    daily_request_budget: int = Field(default=6000, ge=1)
    redirect_share_min: float = Field(default=0.01, ge=0, le=1)
    volume_tolerance: float = Field(default=0.3, ge=0, le=1)
    single_title_share_flag: float = Field(default=0.05, ge=0, le=1)
    totals_confirmed: bool = False
    projects: tuple[str, ...] = Field(default=("en.wikipedia",), min_length=1)
    dump_top_n: int = Field(default=5000, ge=1)
    max_memory_mb: int = Field(default=1536, ge=64)
    agent: Literal["user", "automated", "spider", "all-agents"] = "user"
    batch_max_bytes: int = Field(default=16777216, ge=1)
    batch_max_records: int = Field(default=500, ge=1)
    rate_groups: RateGroups = RateGroups()


class Settings(BaseSettings):
    """Validated pipeline configuration.

    Precedence (highest first): environment variables, then the repository ``.env`` file, then
    values passed to the constructor (``load_settings`` passes the YAML file contents), then
    defaults.
    """

    model_config = SettingsConfigDict(
        env_prefix="WIKITRENDS_",
        env_nested_delimiter="__",
        extra="forbid",
        frozen=True,
    )

    user_agent: UserAgentSettings = UserAgentSettings()
    http: HttpSettings = HttpSettings()
    ingest: IngestSettings = IngestSettings()
    lake: LakeSettings = LakeSettings()
    snapshots: SnapshotSettings = SnapshotSettings()
    retention: RetentionSettings = RetentionSettings()

    # Secret: environment only (GITHUB_TOKEN is the name GitHub Actions provides).
    github_token: SecretStr | None = Field(default=None, exclude=True)

    _base_dir: Path = PrivateAttr(default_factory=lambda: Path.cwd().resolve())

    def resolve_path(self, path: Path) -> Path:
        """Absolute path for a config path, relative ones anchored at the repository root."""
        return path if path.is_absolute() else (self._base_dir / path).resolve()

    @property
    def lake_root(self) -> Path:
        return self.resolve_path(self.lake.root)

    @property
    def snapshot_local_root(self) -> Path:
        return self.resolve_path(self.snapshots.local_root)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (env_settings, dotenv_settings, init_settings)

    def require_contact(self) -> str:
        """Return the User-Agent contact or fail; call before any Wikimedia request."""
        if not self.user_agent.contact:
            raise ConfigError(
                "user_agent.contact is not set. Set WIKITRENDS_USER_AGENT__CONTACT to the public "
                "repository URL (e.g. https://github.com/<owner>/wikitrends)."
            )
        return self.user_agent.contact

    def user_agent_string(self, library: str = "httpx", library_version: str | None = None) -> str:
        """``WikiTrends/<version> (<contact>) <library>/<version>`` per the Wikimedia UA policy."""
        if library_version is None:
            import httpx  # noqa: PLC0415 - only needed here

            library_version = httpx.__version__
        contact = self.require_contact()
        return f"{self.user_agent.client}/{__version__} ({contact}) {library}/{library_version}"

    def public_dump(self) -> dict[str, Any]:
        """Settings safe to print or log (no secrets)."""
        data = self.model_dump(mode="json")
        data["github_token"] = "set" if self.github_token else "unset"
        return data


def resolve_config_path(config_path: Path | None = None, cwd: Path | None = None) -> Path | None:
    """Explicit path, else ``$WIKITRENDS_CONFIG``, else the nearest ``config/pipeline.yaml``
    in the working directory or any parent (so commands work from ``pipeline/`` too)."""
    if config_path is not None:
        return config_path
    env = os.environ.get(CONFIG_PATH_ENV)
    if env:
        return Path(env)
    start = (cwd or Path.cwd()).resolve()
    for directory in (start, *start.parents):
        candidate = directory / DEFAULT_CONFIG_PATH
        if candidate.is_file():
            return candidate
    return None


def base_dir_for(config_path: Path | None) -> Path:
    """Relative paths in the config resolve against the repository root (parent of ``config/``)."""
    if config_path is None:
        return Path.cwd().resolve()
    resolved = config_path.resolve()
    return resolved.parent.parent if resolved.parent.name == "config" else resolved.parent


def load_settings(config_path: Path | None = None) -> Settings:
    """Load and validate settings; raise ``ConfigError`` naming the offending key."""
    path = resolve_config_path(config_path)
    base_dir = base_dir_for(path)
    file_values = _read_yaml(path) if path is not None else {}
    env_file = base_dir / ".env"
    dotenv = {k: v for k, v in dotenv_values(env_file).items() if v} if env_file.is_file() else {}
    token = os.environ.get("GITHUB_TOKEN") or dotenv.get("GITHUB_TOKEN")
    try:
        settings = Settings(
            **file_values,
            github_token=SecretStr(token) if token else None,
            _env_file=env_file if env_file.is_file() else None,
        )
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(exc)) from exc
    settings._base_dir = base_dir
    return settings


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    if "github_token" in data:
        raise ConfigError(f"{path}: secrets must not be stored in config files (github_token)")
    return data


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        key = ".".join(str(p) for p in err["loc"]) or "<root>"
        parts.append(f"{key}: {err['msg']}")
    return "invalid configuration: " + "; ".join(parts)
