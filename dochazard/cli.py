"""Command-line interface for DocHazard."""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import typer

from dochazard import APP_NAME, __version__
from dochazard.config import Config, ConfigError, load_config
from dochazard.core.validation import ValidationResult, validate_pdf_bytes, validate_pdf_file
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.utils.filesystem import (
    FilesystemError,
    OutputExistsError,
    OutputPathError,
    iter_pdf_files,
    resolve_output_path,
    write_bytes,
)
from dochazard.utils.hashing import sha256_bytes
from dochazard.utils.logging import configure_logging, get_logger

__all__ = ["app"]

_log = get_logger("cli")

app = typer.Typer(
    name=APP_NAME,
    help=(
        "Offensive PDF security testing and research framework.\n\n"
        "Version 0.1 implements the PDF object model, deterministic serialization, "
        "basic generation, structural validation, configuration and logging."
    ),
    no_args_is_help=True,
    add_completion=False,
)

config_app = typer.Typer(help="Inspect DocHazard configuration.")
app.add_typer(config_app, name="config")


@dataclass(slots=True)
class CliState:
    config: Config


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"{APP_NAME} {__version__}")
        raise typer.Exit()


def _state(ctx: typer.Context) -> CliState:
    if not isinstance(ctx.obj, CliState):
        raise RuntimeError("CLI state was not initialised")
    return ctx.obj


def _fail(message: str, *, code: int = 1) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code=code)


def _json(value: Any) -> None:
    typer.echo(json.dumps(value, indent=2, sort_keys=True))


@app.callback()
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        metavar="",
        is_eager=True,
        callback=_version_callback,
        help="Show the DocHazard version and exit.",
    ),
    config_path: Path | None = typer.Option(
        None,
        "--config",
        "-c",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Path to a TOML configuration file.",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", metavar="", help="Enable debug logging."
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", metavar="", help="Only log errors."),
    log_format: str | None = typer.Option(
        None,
        "--log-format",
        help="Log output format: text or json.",
    ),
) -> None:
    """Load configuration and configure logging for every command."""

    if verbose and quiet:
        _fail("--verbose and --quiet are mutually exclusive", code=2)

    if log_format is not None and log_format not in {"text", "json"}:
        _fail("--log-format must be 'text' or 'json'", code=2)

    try:
        configuration = load_config(config_path)
        if log_format is not None:
            configuration = configuration.with_overrides(log_format=log_format)
        configure_logging(
            level=configuration.log_level,
            format=configuration.log_format,
            quiet=quiet,
            verbose=verbose,
        )
    except (ConfigError, ValueError) as exc:
        _fail(str(exc), code=2)

    ctx.obj = CliState(config=configuration)
    _log.debug(
        "configuration loaded",
        extra={
            "dh_config": (
                str(configuration.config_path)
                if configuration.config_path is not None
                else "<none>"
            )
        },
    )


def _writable_directory_check(directory: Path) -> tuple[bool, str]:
    candidate = directory.expanduser()
    if candidate.exists():
        if not candidate.is_dir():
            return False, f"{candidate} exists but is not a directory"
        if not os.access(candidate, os.W_OK):
            return False, f"{candidate} is not writable"
        return True, f"{candidate} is writable"
    parent = candidate.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if os.access(parent, os.W_OK):
        return True, f"{candidate} can be created under {parent}"
    return False, f"{parent} is not writable, so {candidate} cannot be created"


@app.command()
def doctor(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    """Check the local environment and optional external tools."""

    state = _state(ctx)
    checks: list[dict[str, Any]] = []

    python_ok = sys.version_info >= (3, 12)
    checks.append(
        {
            "name": "python",
            "required": True,
            "ok": python_ok,
            "detail": platform.python_version() + ("" if python_ok else " (need >= 3.12)"),
        }
    )
    checks.append(
        {
            "name": "package",
            "required": True,
            "ok": True,
            "detail": f"{APP_NAME} {__version__}",
        }
    )

    output_ok, output_detail = _writable_directory_check(state.config.output_dir)
    checks.append(
        {
            "name": "output_directory",
            "required": True,
            "ok": output_ok,
            "detail": output_detail,
        }
    )

    config_detail = (
        str(state.config.config_path) if state.config.config_path else "no configuration file found"
    )
    checks.append(
        {
            "name": "configuration",
            "required": True,
            "ok": True,
            "detail": config_detail,
        }
    )

    for tool in ("qpdf", "pdfinfo", "pdftotext", "mutool"):
        location = shutil.which(tool)
        checks.append(
            {
                "name": f"tool:{tool}",
                "required": False,
                "ok": location is not None,
                "detail": location or "not installed",
            }
        )

    checks.append(
        {
            "name": "network",
            "required": False,
            "ok": not state.config.network_enabled,
            "detail": (
                "enabled by configuration (no network code runs in version 0.1)"
                if state.config.network_enabled
                else "disabled"
            ),
        }
    )

    overall_ok = all(check["ok"] for check in checks if check["required"])
    _log.debug("environment checks completed", extra={"dh_ok": overall_ok})
    if json_output:
        _json({"ok": overall_ok, "checks": checks})
    else:
        typer.echo("DocHazard environment check")
        for check in checks:
            marker = "OK" if check["ok"] else ("FAIL" if check["required"] else "WARN")
            requirement = "required" if check["required"] else "optional"
            typer.echo(f"[{marker}] {check['name']} ({requirement}): {check['detail']}")

    if not overall_ok:
        raise typer.Exit(1)


@app.command()
def generate(
    ctx: typer.Context,
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Output file or directory. Defaults to the configured output directory.",
    ),
    title: str | None = typer.Option(None, "--title", help="Document title."),
    text: str | None = typer.Option(None, "--text", help="Body text for the generated page."),
    seed: int | None = typer.Option(None, "--seed", help="Non-negative generation seed."),
    force: bool = typer.Option(
        False, "--force", metavar="", help="Replace an existing output file."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    """Generate the version 0.1 foundation PDF."""

    state = _state(ctx)
    configuration = state.config
    resolved_seed = configuration.seed if seed is None else seed
    if resolved_seed < 0:
        _fail("--seed must be non-negative", code=2)

    spec_defaults = DocumentSpec()
    spec = DocumentSpec(
        title=title if title is not None else spec_defaults.title,
        text=text if text is not None else spec_defaults.text,
        seed=resolved_seed,
    )
    data = generate_minimal_pdf(spec)

    validation: ValidationResult | None = None
    if configuration.validate_after_generate:
        validation = validate_pdf_bytes(
            data,
            max_bytes=configuration.max_artifact_bytes,
        )
        if not validation.valid:
            for issue in validation.errors:
                typer.echo(f"validation error: {issue.code}: {issue.message}", err=True)
            _fail("generated document failed structural validation; nothing was written")

    target = (
        configuration.output_dir / "minimal.pdf"
        if output is None
        else resolve_output_path(output, "minimal.pdf")
    )
    try:
        written = write_bytes(
            target,
            data,
            force=force,
            max_bytes=configuration.max_artifact_bytes,
        )
    except OutputExistsError:
        _fail(
            f"refusing to overwrite {target}; pass --force to replace it",
            code=1,
        )
    except (FilesystemError, OSError) as exc:
        _fail(str(exc))

    payload = {
        "status": "generated",
        "path": str(written),
        "sha256": sha256_bytes(data),
        "size": len(data),
        "seed": resolved_seed,
        "validation": validation.to_dict() if validation else None,
    }
    _log.info(
        "generated PDF",
        extra={
            "dh_path": str(written),
            "dh_size": len(data),
            "dh_sha256": payload["sha256"],
        },
    )
    if json_output:
        _json(payload)
    else:
        typer.echo(f"generated: {written}")
        typer.echo(f"sha256:    {payload['sha256']}")
        typer.echo(f"size:      {payload['size']} bytes")
        if validation is not None:
            typer.echo(f"validation: {'valid' if validation.valid else 'invalid'}")


def _print_validation(result: ValidationResult, *, json_output: bool) -> None:
    if json_output:
        return
    status = "PASS" if result.valid else "FAIL"
    suffix = f" (version {result.version}, {result.object_count} objects)" if result.version else ""
    typer.echo(f"[{status}] {result.path or '<bytes>'}{suffix}")
    for issue in result.issues:
        typer.echo(f"  {issue.severity}: {issue.code}: {issue.message}")


@app.command()
def validate(
    ctx: typer.Context,
    path: Path = typer.Argument(
        ...,
        exists=True,
        readable=True,
        help="PDF file or directory to validate.",
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    """Validate PDF structure without opening or executing the document."""

    state = _state(ctx)
    results: list[ValidationResult] = []
    errors: list[str] = []

    try:
        files = list(iter_pdf_files(path))
    except (FileNotFoundError, OutputPathError) as exc:
        _fail(str(exc))

    if not files:
        _fail(f"no PDF files found under {path}")

    for file_path in files:
        try:
            result = validate_pdf_file(
                file_path,
                max_bytes=state.config.max_artifact_bytes,
            )
        except OSError as exc:
            errors.append(f"{file_path}: {exc}")
            continue
        results.append(result)
        _print_validation(result, json_output=json_output)

    valid_count = sum(1 for result in results if result.valid)
    invalid_count = len(results) - valid_count
    _log.debug(
        "validation completed",
        extra={
            "dh_checked": len(results),
            "dh_valid": valid_count,
            "dh_invalid": invalid_count,
        },
    )

    if json_output:
        _json(
            {
                "status": "ok" if invalid_count == 0 and not errors else "failed",
                "checked": len(results),
                "valid": valid_count,
                "invalid": invalid_count,
                "errors": errors,
                "results": [result.to_dict() for result in results],
            }
        )
    else:
        typer.echo(f"summary: {len(results)} checked, {valid_count} valid, {invalid_count} invalid")
        for error in errors:
            typer.echo(f"error: {error}", err=True)

    if invalid_count or errors:
        raise typer.Exit(1)


@config_app.command("show")
def config_show(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    """Show the resolved configuration."""

    state = _state(ctx)
    values = state.config.to_dict()
    if json_output:
        _json(values)
        return
    for key, value in values.items():
        if value is None:
            value = "<none>"
        typer.echo(f"{key} = {value}")


@config_app.command("path")
def config_path(ctx: typer.Context) -> None:
    """Show the configuration file in use, if any."""

    state = _state(ctx)
    if state.config.config_path is None:
        typer.echo("no configuration file found")
    else:
        typer.echo(str(state.config.config_path))
