"""Error hierarchy. Each class maps to one CLI exit code."""

from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    CONFIG = 2
    UPSTREAM = 3
    DATA_QUALITY = 4
    STORAGE = 5
    NOT_IMPLEMENTED = 64


class WikiTrendsError(Exception):
    """Base class for expected, user-facing failures."""

    exit_code: ExitCode = ExitCode.CONFIG


class ConfigError(WikiTrendsError):
    exit_code = ExitCode.CONFIG


class UpstreamError(WikiTrendsError):
    """A remote service (Wikimedia, GitHub) failed or returned something unusable."""

    exit_code = ExitCode.UPSTREAM


class DataQualityError(WikiTrendsError):
    exit_code = ExitCode.DATA_QUALITY


class StorageError(WikiTrendsError):
    exit_code = ExitCode.STORAGE


class IntegrityError(StorageError):
    """Content does not match its recorded checksum or size."""


class InvalidKeyError(StorageError):
    """A lake key or manifest path is unsafe or malformed."""


class SnapshotNotFoundError(StorageError):
    pass


class NotImplementedYetError(WikiTrendsError):
    exit_code = ExitCode.NOT_IMPLEMENTED


class BudgetExhaustedError(WikiTrendsError):
    """The run's request budget is used up. Callers persist progress and stop cleanly."""

    exit_code = 0  # type: ignore[assignment]  # not a failure (Requirement 1.7)
