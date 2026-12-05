"""Tests for configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.config import Config, ConfigError, find_config_file, load_config


def test_default_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    config = load_config(env={}, cwd=tmp_path)
    assert config.output_dir == Path("artifacts")
    assert config.seed == 0
    assert config.network_enabled is False
    assert config.config_path is None


def test_toml_config(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        """
[dochazard]
output_dir = "out"
seed = 12
log_level = "debug"
log_format = "json"
max_artifact_bytes = 1234
network_enabled = false
validate_after_generate = false
""".strip()
    )
    config = load_config(path)
    assert config.output_dir == Path("out")
    assert config.seed == 12
    assert config.log_level == "debug"
    assert config.log_format == "json"
    assert config.max_artifact_bytes == 1234
    assert config.validate_after_generate is False
    assert config.config_path == path


def test_config_root_table_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('seed = 4\noutput_dir = "x"\n')
    config = load_config(path)
    assert config.seed == 4
    assert config.output_dir == Path("x")


def test_environment_overrides_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[dochazard]\nseed = 1\noutput_dir = 'file-out'\n")
    config = load_config(
        path,
        env={
            "DOCHAZARD_SEED": "9",
            "DOCHAZARD_OUTPUT_DIR": "env-out",
            "DOCHAZARD_LOG_LEVEL": "info",
            "DOCHAZARD_LOG_FORMAT": "json",
            "DOCHAZARD_NETWORK": "yes",
        },
    )
    assert config.seed == 9
    assert config.output_dir == Path("env-out")
    assert config.log_level == "info"
    assert config.log_format == "json"
    assert config.network_enabled is True


def test_find_config_file_in_cwd(tmp_path: Path) -> None:
    path = tmp_path / "dochazard.toml"
    path.write_text("[dochazard]\nseed = 2\n")
    assert find_config_file(cwd=tmp_path, env={}) == path


def test_explicit_env_config_must_exist(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        find_config_file(cwd=tmp_path, env={"DOCHAZARD_CONFIG": str(tmp_path / "missing.toml")})


def test_missing_explicit_config(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.toml")


def test_unknown_key_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[dochazard]\nunknown = true\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_invalid_seed_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[dochazard]\nseed = -1\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_invalid_boolean_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[dochazard]\nnetwork_enabled = 'sometimes'\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_invalid_log_format_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[dochazard]\nlog_format = 'xml'\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_config_with_overrides() -> None:
    config = Config(seed=1).with_overrides(seed=2, output_dir="new")
    assert config.seed == 2
    assert config.output_dir == Path("new")


def test_config_to_dict() -> None:
    payload = Config(seed=3).to_dict()
    assert payload["seed"] == 3
    assert payload["config_path"] is None
