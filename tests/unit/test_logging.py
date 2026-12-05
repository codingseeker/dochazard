"""Tests for logging configuration."""

from __future__ import annotations

import json
import logging

import pytest

from dochazard.utils.logging import configure_logging, get_logger


def test_text_logging(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="info", format="text")
    get_logger("test").info("hello")
    captured = capsys.readouterr()
    assert "INFO dochazard.test: hello" in captured.err


def test_json_logging(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="info", format="json")
    get_logger("test").warning("careful", extra={"dh_artifact": "a.pdf"})
    captured = capsys.readouterr()
    payload = json.loads(captured.err.strip())
    assert payload["level"] == "warning"
    assert payload["message"] == "careful"
    assert payload["artifact"] == "a.pdf"


def test_quiet_only_logs_errors(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="debug", quiet=True)
    logger = get_logger("test")
    logger.info("hidden")
    logger.error("shown")
    captured = capsys.readouterr()
    assert "hidden" not in captured.err
    assert "shown" in captured.err


def test_verbose_logging(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(verbose=True)
    get_logger("test").debug("visible")
    assert "visible" in capsys.readouterr().err


def test_conflicting_flags() -> None:
    with pytest.raises(ValueError):
        configure_logging(quiet=True, verbose=True)


def test_invalid_level() -> None:
    with pytest.raises(ValueError):
        configure_logging(level="loud")


def test_invalid_format() -> None:
    with pytest.raises(ValueError):
        configure_logging(format="xml")


def test_handlers_are_not_duplicated() -> None:
    configure_logging()
    configure_logging()
    logger = logging.getLogger("dochazard")
    assert len(logger.handlers) == 1
