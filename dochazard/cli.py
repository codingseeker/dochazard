from __future__ import annotations

import json
import os
import platform
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

import typer

from dochazard import APP_NAME, __version__
from dochazard.callback import (
    CallbackClient,
    CallbackConfig,
    CallbackEvent,
    CallbackEventStore,
    LocalCallbackReceiver,
    make_correlation_id,
)
from dochazard.campaign import CampaignConfig, load_campaign
from dochazard.campaign.engine import run_campaign
from dochazard.campaign.result import CampaignResult
from dochazard.config import Config, ConfigError, load_config
from dochazard.core.loader import PdfLoadError
from dochazard.core.validation import ValidationResult, validate_pdf_bytes, validate_pdf_file
from dochazard.differential import compare_processor_results
from dochazard.formats import (
    UnknownFormatError,
    detect_format,
    format_infos,
    signals_for_path,
    validate_file,
)
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.modules.manifest import Module, ModuleContext
from dochazard.modules.registry import (
    ModuleRegistry,
    ModuleSelectionError,
    get_registry,
)
from dochazard.modules.validation import (
    ModuleValidationResult,
    validate_module_artifact,
)
from dochazard.processors import create_processor_manager
from dochazard.reports import (
    build_csv_report,
    build_html_report,
    build_json_report,
    build_markdown_report,
    build_sarif_report,
)
from dochazard.transforms.pipeline import apply_pipeline
from dochazard.transforms.registry import (
    TransformationRegistry,
    TransformationSelectionError,
    get_transformation_registry,
)
from dochazard.utils.filesystem import (
    FilesystemError,
    OutputExistsError,
    OutputPathError,
    iter_pdf_files,
    resolve_output_path,
    write_bytes,
)
from dochazard.utils.hashing import sha256_bytes
from dochazard.utils.identifiers import safe_slug
from dochazard.utils.logging import configure_logging, get_logger

__all__ = ["app"]

_log = get_logger("cli")

app = typer.Typer(
    name=APP_NAME,
    help=(
        "Offensive PDF security testing and research framework.\n\n"
        "Version 1.0 implements the PDF object model, deterministic serialization, "
        "the security test module library, structural validation, transformation "
        "pipelines, callback infrastructure, campaign engine, processor adapters, "
        "reporting and logging."
    ),
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect DocHazard configuration.")
modules_app = typer.Typer(help="List and inspect PDF security test modules.")
callback_app = typer.Typer(help="Run local callback receivers and send controlled callback events.")
campaign_app = typer.Typer(help="Create, run and report on DocHazard campaigns.")
targets_app = typer.Typer(help="List and check configured PDF target processors.")
processors_app = typer.Typer(help="List configured processors and capabilities.")
formats_app = typer.Typer(help="List supported formats and inspect files.")
app.add_typer(config_app, name="config")
app.add_typer(modules_app, name="modules")
app.add_typer(callback_app, name="callback")
app.add_typer(campaign_app, name="campaign")
app.add_typer(targets_app, name="targets")
app.add_typer(processors_app, name="processors")
app.add_typer(formats_app, name="formats")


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


def _registry() -> ModuleRegistry:
    return get_registry()


def _transformation_registry() -> TransformationRegistry:
    return get_transformation_registry()


_callback_store = CallbackEventStore()
_callback_client = CallbackClient()
_callback_receiver: LocalCallbackReceiver | None = None
_last_campaign_result: CampaignResult | None = None


def _module_rows(modules: tuple[Module, ...]) -> list[dict[str, Any]]:
    return [
        {
            "id": module.id,
            "name": module.manifest.name,
            "category": str(module.category),
            "safety": str(module.manifest.safety_classification),
            "external_interaction": str(module.manifest.external_interaction),
            "target_feature": module.manifest.target_feature,
        }
        for module in modules
    ]


def _print_module_rows(rows: list[dict[str, Any]]) -> None:
    if not rows:
        typer.echo("no modules matched")
        return
    id_width = max(len("ID"), *(len(str(row["id"])) for row in rows))
    category_width = max(len("CATEGORY"), *(len(str(row["category"])) for row in rows))
    safety_width = max(len("SAFETY"), *(len(str(row["safety"])) for row in rows))
    typer.echo(
        f"{'ID':<{id_width}}  {'CATEGORY':<{category_width}}  {'SAFETY':<{safety_width}}  NAME"
    )
    for row in rows:
        typer.echo(
            f"{row['id']:<{id_width}}  {row['category']:<{category_width}}  "
            f"{row['safety']:<{safety_width}}  {row['name']}"
        )


def _print_module_info(module: Module) -> None:
    manifest = module.manifest
    fields = [
        ("id", manifest.id),
        ("name", manifest.name),
        ("category", str(manifest.category)),
        ("version", manifest.version),
        ("description", manifest.description),
        ("target_feature", manifest.target_feature),
        ("expected_document_behavior", manifest.expected_document_behavior),
        ("expected_security_behavior", manifest.expected_security_behavior),
        ("safety_classification", str(manifest.safety_classification)),
        ("external_interaction", str(manifest.external_interaction)),
        ("required_configuration", ", ".join(manifest.required_configuration) or "<none>"),
        ("expected_structurally_valid", str(manifest.expected_structurally_valid)),
        ("references", ", ".join(manifest.references) or "<none>"),
        ("tags", ", ".join(manifest.tags) or "<none>"),
    ]
    for key, value in fields:
        typer.echo(f"{key}: {value}")
    if manifest.notes:
        typer.echo("notes:")
        for note in manifest.notes:
            typer.echo(f"  - {note}")


def _select_modules(
    module_ids: list[str] | None,
    category: str | None,
    all_modules: bool,
    exclude_ids: list[str] | None = None,
) -> tuple[Module, ...]:
    ids = [item for value in (module_ids or []) for item in value.split(",") if item]
    excluded = [item for value in (exclude_ids or []) for item in value.split(",") if item]
    if not ids and category is None and not all_modules:
        if excluded:
            _fail("--exclude requires --module, --category or --all", code=2)
        return ()
    try:
        return _registry().select(
            ids,
            category=category,
            all_modules=all_modules,
            exclude=excluded,
        )
    except ModuleSelectionError as exc:
        _fail(str(exc), code=2)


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


@app.command(help="Check the local environment, modules and optional external tools.")
def doctor(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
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

    module_count = len(_registry().all())
    checks.append(
        {
            "name": "modules",
            "required": True,
            "ok": module_count > 0,
            "detail": f"{module_count} registered test modules",
        }
    )

    transformation_count = len(_transformation_registry().all())
    checks.append(
        {
            "name": "transformations",
            "required": True,
            "ok": transformation_count > 0,
            "detail": f"{transformation_count} registered transformations",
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
                "enabled by configuration (no network code runs in version 1.0)"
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


def _write_artifact(
    target: Path,
    data: bytes,
    *,
    configuration: Config,
    force: bool,
) -> Path:
    try:
        return write_bytes(
            target,
            data,
            force=force,
            max_bytes=configuration.max_artifact_bytes,
        )
    except OutputExistsError:
        _fail(f"refusing to overwrite {target}; pass --force to replace it")
    except (FilesystemError, OSError) as exc:
        _fail(str(exc))


def _module_output_target(
    output: Path | None,
    default_directory: Path,
    module: Module,
    *,
    single: bool,
) -> Path:
    filename = f"{safe_slug(module.id)}.pdf"
    if output is None:
        return default_directory / filename
    if single:
        return resolve_output_path(output, filename)
    path = output.expanduser()
    if path.exists() and path.is_file():
        _fail("multiple modules require an output directory, not a file", code=2)
    if path.suffix and not path.exists():
        _fail("multiple modules require an output directory, not a file", code=2)
    return resolve_output_path(path, filename)


def _module_result(
    module: Module,
    data: bytes,
    written: Path,
    validation: ModuleValidationResult | None,
    *,
    seed: int,
) -> dict[str, Any]:
    return {
        "status": "generated",
        "module": module.id,
        "module_name": module.manifest.name,
        "category": str(module.category),
        "path": str(written),
        "sha256": sha256_bytes(data),
        "size": len(data),
        "seed": seed,
        "expected_structurally_valid": module.manifest.expected_structurally_valid,
        "validation": validation.to_dict() if validation else None,
    }


def _print_module_result(result: dict[str, Any]) -> None:
    typer.echo(f"generated: {result['path']}")
    typer.echo(f"module:    {result['module']} ({result['module_name']})")
    typer.echo(f"sha256:    {result['sha256']}")
    typer.echo(f"size:      {result['size']} bytes")
    validation = result.get("validation")
    if isinstance(validation, dict):
        typer.echo(f"validation: {'valid' if validation['valid'] else 'invalid'}")


def _generate_modules(
    selected: tuple[Module, ...],
    configuration: Config,
    *,
    output: Path | None,
    seed: int,
    force: bool,
    json_output: bool,
    external_target: str | None,
) -> None:
    single = len(selected) == 1
    results: list[dict[str, Any]] = []
    for module in selected:
        context = ModuleContext(seed=seed, external_target=external_target)
        data = module.build(context)
        validation: ModuleValidationResult | None = None
        if configuration.validate_after_generate:
            validation = validate_module_artifact(
                module,
                data,
                max_bytes=configuration.max_artifact_bytes,
            )
            if not validation.valid:
                for check in validation.errors:
                    typer.echo(
                        f"module validation error: {check.code}: {check.message}",
                        err=True,
                    )
                for issue in validation.structural.errors:
                    typer.echo(
                        f"structural validation error: {issue.code}: {issue.message}",
                        err=True,
                    )
                _fail(f"module {module.id} produced an invalid artifact; nothing was written")

        target = _module_output_target(
            output,
            configuration.output_dir,
            module,
            single=single,
        )
        written = _write_artifact(target, data, configuration=configuration, force=force)
        result = _module_result(module, data, written, validation, seed=seed)
        results.append(result)
        _log.info(
            "generated module artifact",
            extra={
                "dh_module": module.id,
                "dh_path": str(written),
                "dh_size": len(data),
                "dh_sha256": result["sha256"],
            },
        )
        if not json_output:
            _print_module_result(result)

    if json_output:
        if single:
            _json(results[0])
        else:
            _json(
                {
                    "status": "generated",
                    "count": len(results),
                    "artifacts": results,
                }
            )
    elif not single:
        typer.echo(f"summary: {len(results)} artifacts generated")


def _generate_foundation(
    configuration: Config,
    *,
    output: Path | None,
    title: str | None,
    text: str | None,
    seed: int,
    force: bool,
    json_output: bool,
) -> None:
    spec_defaults = DocumentSpec()
    spec = DocumentSpec(
        title=title if title is not None else spec_defaults.title,
        text=text if text is not None else spec_defaults.text,
        seed=seed,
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
    written = _write_artifact(target, data, configuration=configuration, force=force)

    payload = {
        "status": "generated",
        "path": str(written),
        "sha256": sha256_bytes(data),
        "size": len(data),
        "seed": seed,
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


@app.command(help="Generate the foundation PDF or selected security test modules.")
def generate(
    ctx: typer.Context,
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Output file or directory. Defaults to the configured output directory.",
    ),
    title: str | None = typer.Option(None, "--title", help="Foundation document title."),
    text: str | None = typer.Option(None, "--text", help="Foundation document body text."),
    seed: int | None = typer.Option(None, "--seed", help="Non-negative generation seed."),
    force: bool = typer.Option(
        False, "--force", metavar="", help="Replace an existing output file."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
    list_modules: bool = typer.Option(
        False, "--list", metavar="", help="List available modules and exit."
    ),
    module_ids: list[str] | None = typer.Option(
        None,
        "--module",
        "-m",
        help="Module ID to generate. Repeat the option or use a comma-separated list.",
    ),
    category: str | None = typer.Option(
        None, "--category", help="Generate every module in a category."
    ),
    all_modules: bool = typer.Option(
        False, "--all", metavar="", help="Generate every registered module."
    ),
    exclude_ids: list[str] | None = typer.Option(
        None,
        "--exclude",
        "-x",
        help="Module ID to exclude. Repeat the option or use a comma-separated list.",
    ),
    external_target: str | None = typer.Option(
        None,
        "--external-target",
        help="Explicit URI used by modules that support external targets.",
    ),
) -> None:
    state = _state(ctx)
    configuration = state.config

    if list_modules:
        modules = _registry().all()
        rows = _module_rows(modules)
        if json_output:
            _json({"count": len(modules), "modules": [module.to_dict() for module in modules]})
        else:
            _print_module_rows(rows)
        return

    resolved_seed = configuration.seed if seed is None else seed
    if resolved_seed < 0:
        _fail("--seed must be non-negative", code=2)

    selected = _select_modules(module_ids, category, all_modules, exclude_ids)
    if selected:
        _generate_modules(
            selected,
            configuration,
            output=output,
            seed=resolved_seed,
            force=force,
            json_output=json_output,
            external_target=external_target,
        )
        return

    _generate_foundation(
        configuration,
        output=output,
        title=title,
        text=text,
        seed=resolved_seed,
        force=force,
        json_output=json_output,
    )


@modules_app.command("list")
def modules_list(
    category: str | None = typer.Option(None, "--category", help="Filter by module category."),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    try:
        modules = _registry().list(category=category)
    except ModuleSelectionError as exc:
        _fail(str(exc), code=2)
    if json_output:
        _json(
            {
                "count": len(modules),
                "category": category,
                "modules": [module.to_dict() for module in modules],
            }
        )
        return
    _print_module_rows(_module_rows(modules))


@modules_app.command("info")
def modules_info(
    module_id: str = typer.Argument(..., help="Module ID such as PDF-ACTION-001."),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    try:
        module = _registry().get(module_id)
    except ModuleSelectionError as exc:
        _fail(str(exc), code=2)
    if json_output:
        _json(module.to_dict())
    else:
        _print_module_info(module)


@modules_app.command("categories")
def modules_categories(
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    categories = _registry().categories()
    if json_output:
        _json({"categories": list(categories)})
        return
    for category in categories:
        count = len(_registry().list(category=category))
        typer.echo(f"{category}: {count}")


def _print_validation(result: ValidationResult, *, json_output: bool) -> None:
    if json_output:
        return
    status = "PASS" if result.valid else "FAIL"
    suffix = f" (version {result.version}, {result.object_count} objects)" if result.version else ""
    typer.echo(f"[{status}] {result.path or '<bytes>'}{suffix}")
    for issue in result.issues:
        typer.echo(f"  {issue.severity}: {issue.code}: {issue.message}")


@app.command(help="Validate PDF structure without opening or executing the document.")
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


def _print_transformation_rows(transformations: tuple[Any, ...]) -> None:
    for transformation in transformations:
        manifest = transformation.manifest
        typer.echo(
            f"{manifest.level}  {manifest.id:<28}  {manifest.name} [{manifest.validity_expected}]"
        )


@app.command(help="Transform a PDF through a deterministic transformation pipeline.")
def transform(
    ctx: typer.Context,
    input_path: Path | None = typer.Argument(
        None,
        exists=True,
        readable=True,
        help="Input PDF file.",
    ),
    level: int | None = typer.Option(
        None,
        "--level",
        "-l",
        help="Transformation level: 0 (identity), 1, 2, 3 or 4 (malformed). Defaults to 1.",
    ),
    transformation_ids: list[str] | None = typer.Option(
        None,
        "--transform",
        "-t",
        help="Transformation ID to apply. Repeat the option or use a comma-separated list.",
    ),
    seed: int | None = typer.Option(None, "--seed", help="Deterministic pipeline seed."),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Output file or directory. Defaults to the configured output directory.",
    ),
    force: bool = typer.Option(
        False, "--force", metavar="", help="Replace an existing output file."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
    validate_output: bool = typer.Option(
        True,
        "--validate/--no-validate",
        help="Validate the transformed bytes and classify the result.",
    ),
    list_transformations: bool = typer.Option(
        False, "--list", metavar="", help="List available transformations and exit."
    ),
) -> None:
    state = _state(ctx)
    configuration = state.config

    if list_transformations:
        transformations = _transformation_registry().all()
        if json_output:
            _json(_transformation_registry().summary())
        else:
            _print_transformation_rows(transformations)
        return

    if input_path is None:
        _fail("an input PDF is required unless --list is used", code=2)
    if not input_path.is_file():
        _fail(f"not a file: {input_path}", code=2)

    resolved_seed = configuration.seed if seed is None else seed
    if resolved_seed < 0:
        _fail("--seed must be non-negative", code=2)

    ids = [item for value in (transformation_ids or []) for item in value.split(",") if item]
    if ids and level is not None:
        _fail("choose either --transform or --level, not both", code=2)
    resolved_level = 1 if level is None else level
    try:
        selected = _transformation_registry().select(
            ids,
            level=None if ids else resolved_level,
        )
    except TransformationSelectionError as exc:
        _fail(str(exc), code=2)

    try:
        source = input_path.read_bytes()
    except OSError as exc:
        _fail(f"cannot read {input_path}: {exc}")

    try:
        result = apply_pipeline(
            source,
            selected,
            seed=resolved_seed,
            validate=validate_output,
            max_bytes=configuration.max_artifact_bytes,
        )
    except (PdfLoadError, ValueError, TypeError) as exc:
        _fail(f"cannot transform {input_path}: {exc}")

    default_filename = (
        f"{safe_slug(input_path.stem)}-transformed.pdf"
        if ids
        else f"{safe_slug(input_path.stem)}-level{resolved_level}.pdf"
    )
    target = (
        configuration.output_dir / default_filename
        if output is None
        else resolve_output_path(output, default_filename)
    )
    written = _write_artifact(
        target,
        result.data,
        configuration=configuration,
        force=force,
    )

    status = "ok" if result.success or not validate_output else "failed"
    payload = {
        "status": status,
        "input": str(input_path),
        "path": str(written),
        "sha256": result.output_sha256,
        "input_sha256": result.input_sha256,
        "size": len(result.data),
        "seed": resolved_seed,
        "level": None if ids else resolved_level,
        "transformations": list(result.transformation_ids),
        "expected_validity": result.expected_validity,
        "validity_status": result.validity_status,
        "semantic_equivalence_expected": result.semantic_equivalence_expected,
        "validation": result.validation.to_dict() if result.validation else None,
        "notes": list(result.notes),
    }
    _log.info(
        "transformed PDF",
        extra={
            "dh_path": str(written),
            "dh_size": len(result.data),
            "dh_sha256": result.output_sha256,
            "dh_validity": result.validity_status,
        },
    )

    if json_output:
        _json(payload)
    else:
        typer.echo(f"transformed: {written}")
        typer.echo(f"sha256:      {result.output_sha256}")
        typer.echo(f"size:        {len(result.data)} bytes")
        typer.echo(f"transforms:  {', '.join(result.transformation_ids)}")
        typer.echo(f"validity:    {result.validity_status} (expected {result.expected_validity})")
        if not validate_output:
            typer.echo("validation:  skipped")
        elif result.validation is not None:
            typer.echo(f"validation:  {'valid' if result.validation.valid else 'invalid'}")
        else:
            typer.echo("validation:  skipped")

    if validate_output and not result.success:
        raise typer.Exit(1)


@config_app.command("show")
def config_show(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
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
    state = _state(ctx)
    if state.config.config_path is None:
        typer.echo("no configuration file found")
    else:
        typer.echo(str(state.config.config_path))


@callback_app.command("start")
def callback_start(
    ctx: typer.Context,
    host: str = typer.Option("127.0.0.1", "--host", help="Local callback receiver host."),
    port: int = typer.Option(8080, "--port", help="Local callback receiver port."),
) -> None:
    global _callback_receiver
    receiver = LocalCallbackReceiver(
        config=CallbackConfig(base_url=f"http://{host}:{port}/callback", host=host, port=port),
        store=_callback_store,
    )
    address = receiver.start()
    _callback_receiver = receiver
    typer.echo(f"listening: {host}:{address}")
    try:
        receiver.wait()
    except KeyboardInterrupt:
        pass
    finally:
        receiver.stop()
        _callback_receiver = None


@callback_app.command("stop")
def callback_stop() -> None:
    global _callback_receiver
    if _callback_receiver is None:
        typer.echo("callback receiver is not running")
        return
    _callback_receiver.stop()
    _callback_receiver = None


@callback_app.command("events")
def callback_events(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    state = _state(ctx)
    del state
    events = _callback_store.list()
    if json_output:
        _json({"events": [event.to_dict() for event in events]})
        return
    for event in events:
        typer.echo(f"{event.event_id} {event.module_id} {event.status} {event.correlation_id}")


@callback_app.command("send")
def callback_send(
    campaign_id: str = typer.Option(..., help="Campaign identifier."),
    module_id: str = typer.Option(..., help="Module identifier."),
    artifact_sha256: str = typer.Option(..., help="Artifact SHA-256."),
    url: str = typer.Option(..., help="Callback endpoint URL."),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    event = CallbackEvent(
        event_id=f"evt-{module_id}-{artifact_sha256[:12]}",
        campaign_id=campaign_id,
        module_id=module_id,
        artifact_sha256=artifact_sha256,
        correlation_id=make_correlation_id(
            seed=0,
            campaign_id=campaign_id,
            module_id=module_id,
            artifact_sha256=artifact_sha256,
        ),
        timestamp=datetime.now(UTC).isoformat(),
        method="POST",
        url=url,
        status="pending",
    )
    sent = _callback_client.send(event, CallbackConfig(base_url=url, network_enabled=True))
    _callback_store.add(sent)
    payload = sent.to_dict()
    if json_output:
        _json(payload)
    else:
        typer.echo(f"event: {sent.event_id}")
        typer.echo(f"module: {sent.module_id}")
        typer.echo(f"status: {sent.status}")


@campaign_app.command("create")
def campaign_create(
    ctx: typer.Context,
    name: str = typer.Option(..., "--name", help="Campaign name."),
    campaign_id: str = typer.Option(..., "--campaign-id", help="Stable campaign identifier."),
    modules: str = typer.Option("", "--modules", help="Comma-separated module IDs."),
    formats: str = typer.Option("", "--formats", help="Comma-separated format IDs."),
    format_tests: str = typer.Option("", "--format-tests", help="Comma-separated format test IDs."),
    processors: str = typer.Option("", "--processors", help="Comma-separated processor names."),
    output: Path = typer.Option(Path("campaign.json"), "--output", help="Output config path."),
) -> None:
    state = _state(ctx)
    del state
    config = CampaignConfig(
        name=name,
        campaign_id=campaign_id,
        modules=tuple(item.strip() for item in modules.split(",") if item.strip()),
        formats=tuple(item.strip() for item in formats.split(",") if item.strip()),
        format_tests=tuple(item.strip() for item in format_tests.split(",") if item.strip()),
        processors=tuple(item.strip() for item in processors.split(",") if item.strip()),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(config.to_dict(), indent=2) + "\n", encoding="utf-8")
    typer.echo(str(output))


@campaign_app.command("run")
def campaign_run(
    ctx: typer.Context,
    config: Path = typer.Option(
        ..., "--config", "-c", exists=True, readable=True, help="Campaign configuration file."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    state = _state(ctx)
    del state
    campaign = load_campaign(config)
    result = run_campaign(
        campaign,
        registry=get_registry(),
        callback_store=_callback_store,
        callback_client=_callback_client,
        processor_manager=create_processor_manager(),
    )
    global _last_campaign_result
    _last_campaign_result = result
    if result.status == "failed":
        raise typer.Exit(code=1)
    if json_output:
        _json(result.to_dict())


@campaign_app.command("status")
def campaign_status(ctx: typer.Context) -> None:
    state = _state(ctx)
    del state
    if _last_campaign_result is None:
        _fail("no campaign result is available", code=2)
    _json(_last_campaign_result.to_dict())


@campaign_app.command("report")
def campaign_report(
    ctx: typer.Context,
    config: Path = typer.Option(
        ..., "--config", "-c", exists=True, readable=True, help="Campaign configuration file."
    ),
    format: str = typer.Option(
        "markdown", "--format", help="Report format: json, markdown, html, csv, sarif."
    ),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Write report to a file or directory."
    ),
) -> None:
    state = _state(ctx)
    del state
    selected = format.strip().lower()
    if selected not in {"json", "markdown", "html", "csv", "sarif"}:
        _fail("report format must be json, markdown, html, csv or sarif", code=2)
    campaign = load_campaign(config)
    result = run_campaign(
        campaign,
        registry=get_registry(),
        callback_store=_callback_store,
        callback_client=_callback_client,
        processor_manager=create_processor_manager(),
    )
    report_payload = build_json_report(
        campaign_result=result,
        campaign=campaign,
        project_version=__version__,
    )
    if output is not None:
        if output.exists() and output.is_dir():
            names = {
                "json": "report.json",
                "markdown": "report.md",
                "html": "report.html",
                "csv": "report.csv",
                "sarif": "report.sarif",
            }
            target = output / names[selected]
        else:
            target = output
        target.parent.mkdir(parents=True, exist_ok=True)
        if selected == "json":
            rendered = json.dumps(report_payload, indent=2, sort_keys=True) + "\n"
        elif selected == "markdown":
            rendered = build_markdown_report(report_payload)
        elif selected == "html":
            rendered = build_html_report(report_payload)
        elif selected == "csv":
            rendered = build_csv_report(report_payload)
        else:
            rendered = (
                json.dumps(build_sarif_report(report_payload), indent=2, sort_keys=True) + "\n"
            )
        target.write_text(rendered, encoding="utf-8")
        typer.echo(str(target))
        return
    if selected == "json":
        _json(report_payload)
    elif selected == "markdown":
        typer.echo(build_markdown_report(report_payload))
    elif selected == "html":
        typer.echo(build_html_report(report_payload))
    elif selected == "csv":
        typer.echo(build_csv_report(report_payload))
    else:
        _json(build_sarif_report(report_payload))


@formats_app.command("list")
def formats_list(
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    infos = [info.to_dict() for info in format_infos()]
    if json_output:
        _json({"count": len(infos), "formats": infos})
        return
    for info in infos:
        extensions = ",".join(info["extensions"])
        typer.echo(f"{info['format_id']}: {info['name']} [{extensions}]")


@app.command(help="Detect a file format from content signatures.")
def detect(
    path: Path = typer.Argument(..., exists=True, readable=True, help="File to inspect."),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    payload = path.read_bytes()
    detection = detect_format(payload)
    extension, mime = signals_for_path(path)
    if detection is None:
        if json_output:
            _json({"path": str(path), "detected": None, "extension": extension, "mime": mime})
        else:
            typer.echo(f"{path}: unknown")
        raise typer.Exit(2)
    result = {
        "path": str(path),
        "detected": detection.to_dict(),
        "extension": extension,
        "mime": mime,
    }
    if json_output:
        _json(result)
        return
    typer.echo(
        f"{path}: {detection.format_id} ({detection.confidence}% confidence, {detection.evidence})"
    )


@app.command(help="Inspect a file and report structure, findings, and security signals.")
def inspect(
    path: Path = typer.Argument(..., exists=True, readable=True, help="File to inspect."),
    format_id: str | None = typer.Option(
        None, "--format", "-f", help="Format id to force during inspection."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    try:
        result = validate_file(path, format_id=format_id)
    except UnknownFormatError as exc:
        _fail(str(exc), code=2)
    except Exception as exc:
        _fail(f"inspection failed for {path}: {exc}", code=1)
    payload = result.to_dict()
    payload["path"] = str(path)
    if json_output:
        _json(payload)
        return
    typer.echo(f"path: {path}")
    typer.echo(f"format: {result.format_id}")
    typer.echo(f"valid: {result.structural.valid}")
    typer.echo(f"risk: {result.security.risk_level}")
    typer.echo(f"findings: {len(result.report.findings)}")
    for finding in result.report.findings[:20]:
        typer.echo(f"- {finding.severity}: {finding.code}: {finding.message}")


@processors_app.command("list")
def processors_list(
    format_id: str | None = typer.Option(
        None, "--format", "-f", help="Filter processors by supported format."
    ),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    manager = create_processor_manager()
    specs = manager.specs_for_format(format_id) if format_id else manager.list()
    if format_id and not specs:
        _fail(f"no processors registered for format: {format_id}", code=2)
    payload = {
        "processors": [spec.to_dict() for spec in specs],
        "format_coverage": manager.format_coverage(),
    }
    if json_output:
        _json(payload)
        return
    for spec in specs:
        status = "available" if manager.check(spec.name) else "missing"
        formats = ",".join(spec.supported_formats)
        typer.echo(f"{spec.name}: {status} [{formats}]")


@targets_app.command("list")
def targets_list(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    state = _state(ctx)
    del state
    manager = create_processor_manager()
    specs = manager.list()
    if json_output:
        _json(
            {
                "processors": [
                    {
                        "name": spec.name,
                        "executable": spec.executable,
                        "supported_operations": list(spec.supported_operations),
                        "timeout_seconds": spec.timeout_seconds,
                        "max_output_bytes": spec.max_output_bytes,
                    }
                    for spec in specs
                ]
            }
        )
        return
    for spec in specs:
        status = "available" if manager.check(spec.name) else "missing"
        typer.echo(f"{spec.name}: {status}")


@targets_app.command("check")
def targets_check(
    ctx: typer.Context,
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    state = _state(ctx)
    del state
    manager = create_processor_manager()
    results = []
    for spec in manager.list():
        results.append(
            {
                "name": spec.name,
                "available": manager.check(spec.name),
                "supported_operations": list(spec.supported_operations),
            }
        )
    if json_output:
        _json({"processors": results})
        return
    for result in results:
        typer.echo(f"{result['name']}: {'available' if result['available'] else 'missing'}")


@app.command(help="Build a JSON, Markdown, HTML, CSV, or SARIF campaign report.")
def report(
    ctx: typer.Context,
    config: Path = typer.Option(
        ..., "--config", "-c", exists=True, readable=True, help="Campaign configuration file."
    ),
    format: str = typer.Option(
        "markdown", "--format", help="Report format: json, markdown, html, csv, sarif."
    ),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Write report to a file or directory."
    ),
) -> None:
    state = _state(ctx)
    del state
    selected = format.strip().lower()
    if selected not in {"json", "markdown", "html", "csv", "sarif"}:
        _fail("report format must be json, markdown, html, csv or sarif", code=2)
    campaign = load_campaign(config)
    result = run_campaign(
        campaign,
        registry=get_registry(),
        callback_store=_callback_store,
        callback_client=_callback_client,
        processor_manager=create_processor_manager(),
    )
    report_payload = build_json_report(
        campaign_result=result,
        campaign=campaign,
        project_version=__version__,
    )
    if selected == "json":
        rendered = json.dumps(report_payload, indent=2, sort_keys=True) + "\n"
    elif selected == "markdown":
        rendered = build_markdown_report(report_payload)
    elif selected == "html":
        rendered = build_html_report(report_payload)
    elif selected == "csv":
        rendered = build_csv_report(report_payload)
    else:
        rendered = json.dumps(build_sarif_report(report_payload), indent=2, sort_keys=True) + "\n"
    if output is not None:
        if output.exists() and output.is_dir():
            names = {
                "json": "report.json",
                "markdown": "report.md",
                "html": "report.html",
                "csv": "report.csv",
                "sarif": "report.sarif",
            }
            target = output / names[selected]
        else:
            target = output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8")
        typer.echo(str(target))
        return
    if selected == "json":
        _json(report_payload)
    elif selected == "sarif":
        _json(build_sarif_report(report_payload))
    else:
        typer.echo(rendered)


@app.command(name="differential", help="Compare PDF processor results and document structures.")
def differential_run(
    ctx: typer.Context,
    artifact: Path = typer.Option(
        ..., "--artifact", "-a", exists=True, readable=True, help="Artifact PDF file."
    ),
    processors: str = typer.Option("pdfinfo", help="Comma-separated processor names."),
    operation: str = typer.Option("info", help="Processor operation."),
    json_output: bool = typer.Option(
        False, "--json", metavar="", help="Emit machine-readable JSON."
    ),
) -> None:
    state = _state(ctx)
    del state
    manager = create_processor_manager()
    results = []
    for name in [item for item in processors.split(",") if item]:
        if not manager.check(name):
            continue
        adapter = manager.adapter_for(name)
        if adapter is None or operation not in adapter.spec.supported_operations:
            continue
        result = adapter.run(str(artifact), operation)
        results.append(result)
    comparison = compare_processor_results(tuple(results))
    if json_output:
        _json(comparison.to_dict())
        return
    typer.echo(f"status: {comparison.status}")
    typer.echo(f"differences: {list(comparison.differences)}")
