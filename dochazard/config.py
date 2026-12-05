"""Configuration loading with TOML files and environment overrides."""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_CONFIG_FILENAME",
    "Config",
    "ConfigError",
    "find_config_file",
    "load_config",
]

DEFAULT_CONFIG_FILENAME = "dochazard.toml"
MAX_ARTIFACT_BYTES = 50 * 1024 * 1024

_ALLOWED_KEYS = {
    "output_dir",
    "seed",
    "log_level",
    "log_format",
    "max_artifact_bytes",
    "network_enabled",
    "validate_after_generate",
}
_ENV_KEYS = {
    "output_dir": "DOCHAZARD_OUTPUT_DIR",
    "seed": "DOCHAZARD_SEED",
    "log_level": "DOCHAZARD_LOG_LEVEL",
    "log_format": "DOCHAZARD_LOG_FORMAT",
    "max_artifact_bytes": "DOCHAZARD_MAX_ARTIFACT_BYTES",
    "network_enabled": "DOCHAZARD_NETWORK",
    "validate_after_generate": "DOCHAZARD_VALIDATE_AFTER_GENERATE",
}


class ConfigError(ValueError):
    """Raised when configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class Config:
    """Resolved DocHazard configuration."""

    output_dir: Path = Path("artifacts")
    seed: int = 0
    log_level: str = "WARNING"
    log_format: str = "text"
    max_artifact_bytes: int = MAX_ARTIFACT_BYTES
    network_enabled: bool = False
    validate_after_generate: bool = True
    config_path: Path | None = None

    def __post_init__(self) -> None:
        if isinstance(self.output_dir, str) and not self.output_dir.strip():
            raise ConfigError("output_dir must not be empty")
        object.__setattr__(self, "output_dir", Path(self.output_dir).expanduser())
        object.__setattr__(self, "log_level", self.log_level.lower())
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ConfigError("seed must be a non-negative integer")
        if self.log_level not in {"critical", "error", "warning", "info", "debug"}:
            raise ConfigError(f"invalid log_level: {self.log_level!r}")
        if self.log_format not in {"text", "json"}:
            raise ConfigError(f"invalid log_format: {self.log_format!r}")
        if (
            isinstance(self.max_artifact_bytes, bool)
            or not isinstance(self.max_artifact_bytes, int)
            or self.max_artifact_bytes < 1
        ):
            raise ConfigError("max_artifact_bytes must be a positive integer")
        if not isinstance(self.network_enabled, bool):
            raise ConfigError("network_enabled must be a boolean")
        if not isinstance(self.validate_after_generate, bool):
            raise ConfigError("validate_after_generate must be a boolean")
        if not str(self.output_dir).strip():
            raise ConfigError("output_dir must not be empty")

    def with_overrides(
        self,
        *,
        output_dir: str | Path | None = None,
        seed: int | None = None,
        log_level: str | None = None,
        log_format: str | None = None,
    ) -> Config:
        changes: dict[str, Any] = {}
        if output_dir is not None:
            changes["output_dir"] = Path(output_dir)
        if seed is not None:
            changes["seed"] = seed
        if log_level is not None:
            changes["log_level"] = log_level
        if log_format is not None:
            changes["log_format"] = log_format
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": str(self.output_dir),
            "seed": self.seed,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "max_artifact_bytes": self.max_artifact_bytes,
            "network_enabled": self.network_enabled,
            "validate_after_generate": self.validate_after_generate,
            "config_path": str(self.config_path) if self.config_path else None,
        }


def find_config_file(
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path | None:
    """Find an explicit or default configuration file, if one exists."""

    environment = os.environ if env is None else env
    explicit = environment.get("DOCHAZARD_CONFIG")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise ConfigError(f"DOCHAZARD_CONFIG does not point to a file: {path}")
        return path

    candidates = [
        (Path.cwd() if cwd is None else cwd) / DEFAULT_CONFIG_FILENAME,
        Path.home() / ".config" / "dochazard" / "config.toml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _coerce_bool(value: Any, key: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalised = value.strip().lower()
        if normalised in {"1", "true", "yes", "on"}:
            return True
        if normalised in {"0", "false", "no", "off"}:
            return False
    raise ConfigError(f"{key} must be a boolean")


def _coerce_int(value: Any, key: str) -> int:
    if isinstance(value, bool):
        raise ConfigError(f"{key} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 10)
        except ValueError as exc:
            raise ConfigError(f"{key} must be an integer") from exc
    raise ConfigError(f"{key} must be an integer")


def load_config(
    path: str | Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    cwd: Path | None = None,
) -> Config:
    """Load configuration from a TOML file and apply environment overrides."""

    environment = os.environ if env is None else env
    config_path: Path | None = (
        Path(path).expanduser() if path is not None else find_config_file(cwd=cwd, env=environment)
    )
    if config_path is not None and not config_path.is_file():
        raise ConfigError(f"configuration file not found: {config_path}")

    values: dict[str, Any] = {}
    if config_path is not None:
        try:
            with config_path.open("rb") as handle:
                parsed = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ConfigError(f"cannot read configuration file {config_path}: {exc}") from exc

        table = parsed.get("dochazard", parsed)
        if not isinstance(table, dict):
            raise ConfigError("[dochazard] must be a TOML table")
        unknown = set(table) - _ALLOWED_KEYS
        if unknown:
            raise ConfigError(
                f"unknown configuration key(s) in {config_path}: {', '.join(sorted(unknown))}"
            )
        values.update(table)

    for key, env_name in _ENV_KEYS.items():
        raw = environment.get(env_name)
        if raw is None:
            continue
        if key == "network_enabled" or key == "validate_after_generate":
            values[key] = _coerce_bool(raw, env_name)
        elif key in {"seed", "max_artifact_bytes"}:
            values[key] = _coerce_int(raw, env_name)
        else:
            values[key] = raw

    if "output_dir" in values and not isinstance(values["output_dir"], str):
        raise ConfigError("output_dir must be a string")
    if "log_level" in values and not isinstance(values["log_level"], str):
        raise ConfigError("log_level must be a string")
    if "log_format" in values and not isinstance(values["log_format"], str):
        raise ConfigError("log_format must be a string")
    if "seed" in values:
        values["seed"] = _coerce_int(values["seed"], "seed")
    if "max_artifact_bytes" in values:
        values["max_artifact_bytes"] = _coerce_int(
            values["max_artifact_bytes"], "max_artifact_bytes"
        )
    if "network_enabled" in values:
        values["network_enabled"] = _coerce_bool(values["network_enabled"], "network_enabled")
    if "validate_after_generate" in values:
        values["validate_after_generate"] = _coerce_bool(
            values["validate_after_generate"], "validate_after_generate"
        )

    try:
        return Config(config_path=config_path, **values)
    except (TypeError, ValueError) as exc:
        raise ConfigError(str(exc)) from exc
