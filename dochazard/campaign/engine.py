from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from dochazard.callback import (
    CallbackClient,
    CallbackEvent,
    CallbackEventStore,
    make_correlation_id,
)
from dochazard.campaign.base import CampaignConfig
from dochazard.campaign.result import CampaignResult, CampaignTestResult
from dochazard.formats import detect_format, format_infos
from dochazard.modules.manifest import ExternalInteraction, ModuleContext
from dochazard.modules.registry import ModuleRegistry
from dochazard.modules.validation import validate_module_artifact
from dochazard.processors import ProcessorManager
from dochazard.testing import get_format_test_registry
from dochazard.transforms.pipeline import apply_pipeline
from dochazard.transforms.registry import get_transformation_registry
from dochazard.utils.filesystem import write_bytes
from dochazard.utils.hashing import sha256_bytes

__all__ = ["run_campaign"]


def _processor_versions(
    processor_manager: ProcessorManager, processor_names: tuple[str, ...]
) -> dict[str, Any]:
    versions: dict[str, Any] = {}
    for name in processor_names:
        adapter = processor_manager.adapter_for(name)
        if adapter is None:
            versions[name] = None
            continue
        versions[name] = adapter.version() if adapter.check() else None
    return versions


def _processor_results(
    *,
    processor_manager: ProcessorManager,
    processor_names: tuple[str, ...],
    artifact_path: Path,
    format_id: str,
    versions: dict[str, Any],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for processor_name in processor_names:
        adapter = processor_manager.adapter_for(processor_name)
        if adapter is None:
            results.append(
                {
                    "processor": processor_name,
                    "operation": "info",
                    "format_id": format_id,
                    "available": False,
                    "returncode": 127,
                    "stdout": "",
                    "stderr": "unknown processor",
                    "timed_out": False,
                    "output_exceeded": False,
                    "version": None,
                }
            )
            continue
        operations = adapter.operations_for(format_id)
        if not operations:
            operations = adapter.operations_for(None)
        operation = operations[0].name if operations else "info"
        if operations and not adapter.supports(format_id):
            results.append(
                {
                    "processor": processor_name,
                    "operation": operation,
                    "format_id": format_id,
                    "available": adapter.check(),
                    "returncode": 2,
                    "stdout": "",
                    "stderr": f"unsupported format: {format_id}",
                    "timed_out": False,
                    "output_exceeded": False,
                    "version": versions.get(processor_name),
                }
            )
            continue
        result = processor_manager.run(
            processor_name, str(artifact_path), operation, format_id=format_id
        )
        results.append(
            {
                "processor": processor_name,
                "operation": operation,
                "format_id": format_id,
                "available": result.available,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "timed_out": result.timed_out,
                "output_exceeded": result.output_exceeded,
                "version": result.version or versions.get(processor_name),
            }
        )
    return results


def _summarize_formats(tests: tuple[CampaignTestResult, ...]) -> tuple[dict[str, Any], ...]:
    buckets: dict[str, dict[str, Any]] = {}
    for test in tests:
        bucket = buckets.setdefault(
            test.format_id,
            {
                "format_id": test.format_id,
                "count": 0,
                "valid": 0,
                "invalid": 0,
                "expected_valid": 0,
                "observed_valid": 0,
                "mismatches": 0,
                "errors": 0,
            },
        )
        bucket["count"] += 1
        if test.expected_valid is True:
            bucket["expected_valid"] += 1
        if test.observed_valid is True:
            bucket["observed_valid"] += 1
            bucket["valid"] += 1
        elif test.observed_valid is False:
            bucket["invalid"] += 1
        if test.expected_valid is not None and test.expected_valid != test.observed_valid:
            bucket["mismatches"] += 1
        if test.error:
            bucket["errors"] += 1
    return tuple(buckets[key] for key in sorted(buckets))


def _metrics(tests: tuple[CampaignTestResult, ...], errors: tuple[str, ...]) -> dict[str, Any]:
    total = len(tests)
    passed = sum(1 for test in tests if test.error is None)
    validity_matches = sum(
        1
        for test in tests
        if test.expected_valid is None or test.expected_valid == test.observed_valid
    )
    with_observations = sum(1 for test in tests if test.callback_observations)
    processor_runs = sum(len(test.processor_results) for test in tests)
    processor_available = sum(
        1 for test in tests for result in test.processor_results if result.get("available")
    )
    return {
        "total_tests": total,
        "successful_tests": passed,
        "failed_tests": total - passed,
        "error_count": len(errors),
        "validity_match_rate": (validity_matches / total) if total else 1.0,
        "callback_observation_count": with_observations,
        "processor_result_count": processor_runs,
        "processor_available_count": processor_available,
        "format_count": len({test.format_id for test in tests}),
    }


def _provenance(
    config: CampaignConfig,
    tests: tuple[CampaignTestResult, ...],
    processor_versions: dict[str, Any],
) -> dict[str, Any]:
    return {
        "campaign_id": config.campaign_id,
        "seed": config.seed,
        "transforms_level": config.transforms_level,
        "modules": list(config.modules),
        "formats": list(config.formats),
        "format_tests": list(config.format_tests),
        "processors": list(config.processors),
        "processor_versions": dict(processor_versions),
        "artifacts": [
            {
                "test_id": test.module_id,
                "format_id": test.format_id,
                "kind": test.kind,
                "artifact_sha256": test.artifact_sha256,
                "input_sha256": test.input_sha256,
                "transformed_sha256": test.transformed_sha256,
                "artifact_path": test.artifact_path,
                "generator": test.generator,
                "transform": dict(test.transform),
                "expected_valid": test.expected_valid,
                "observed_valid": test.observed_valid,
            }
            for test in tests
        ],
    }


def _select_format_tests(config: CampaignConfig) -> tuple[Any, ...]:
    registry = get_format_test_registry()
    if config.format_tests:
        return tuple(registry.get(test_id) for test_id in sorted(config.format_tests))
    if config.formats:
        tests: list[Any] = []
        known_formats = {info.format_id for info in format_infos()}
        for format_id in sorted(config.formats):
            if format_id not in known_formats:
                raise ValueError(f"unknown format id: {format_id}")
            tests.extend(registry.by_format(format_id))
        return tuple(tests)
    return ()


def run_campaign(
    config: CampaignConfig,
    *,
    registry: ModuleRegistry,
    callback_store: CallbackEventStore,
    callback_client: CallbackClient,
    processor_manager: ProcessorManager,
    artifact_dir: Path | None = None,
) -> CampaignResult:
    output = artifact_dir if artifact_dir is not None else Path(config.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    tests: list[CampaignTestResult] = []
    errors: list[str] = []
    generated_count = 0
    processor_names = tuple(config.processors or ("pdfinfo",))
    processor_versions = _processor_versions(processor_manager, processor_names)
    with tempfile.TemporaryDirectory(prefix="dochazard-campaign-", dir=str(output)) as temporary:
        directory = Path(temporary)
        for module_id in sorted(config.modules):
            if generated_count >= config.max_documents:
                break
            try:
                module = registry.get(module_id)
            except Exception as exc:
                errors.append(f"{module_id}: {exc}")
                continue
            context = ModuleContext(seed=config.seed, external_target=config.callback.base_url)
            data = module.build(context)
            module_validation = validate_module_artifact(
                module,
                data,
                max_bytes=50 * 1024 * 1024,
            )
            transformed = apply_pipeline(
                data,
                get_transformation_registry().pipeline_for_level(config.transforms_level),
                seed=config.seed,
                validate=True,
                max_bytes=50 * 1024 * 1024,
            )
            artifact_path = directory / f"{module_id.lower()}.pdf"
            write_bytes(artifact_path, data, max_bytes=50 * 1024 * 1024)
            artifact_sha256 = sha256_bytes(data)
            transformed_sha256 = sha256_bytes(transformed.data)
            generated_count += 1
            callback_observations: list[dict[str, Any]] = []
            if module.manifest.external_interaction != ExternalInteraction.NONE:
                event = CallbackEvent(
                    event_id=f"evt-{module_id}-{artifact_sha256[:12]}",
                    campaign_id=config.campaign_id,
                    module_id=module.id,
                    artifact_sha256=artifact_sha256,
                    correlation_id=make_correlation_id(
                        seed=config.seed,
                        campaign_id=config.campaign_id,
                        module_id=module.id,
                        artifact_sha256=artifact_sha256,
                    ),
                    timestamp="1970-01-01T00:00:00Z",
                    method=config.callback.method,
                    url=config.callback.base_url,
                    status="pending",
                )
                if config.network_enabled:
                    sent = callback_client.send(event, config.callback)
                    callback_store.add(sent)
                    callback_observations.append(
                        {
                            "module_id": module.id,
                            "correlation_id": event.correlation_id,
                            "status": sent.status,
                            "event": sent.to_dict(),
                        }
                    )
                else:
                    callback_observations.append(
                        {
                            "module_id": module.id,
                            "correlation_id": event.correlation_id,
                            "status": "network-disabled",
                        }
                    )
            processor_results = _processor_results(
                processor_manager=processor_manager,
                processor_names=processor_names,
                artifact_path=artifact_path,
                format_id="pdf",
                versions=processor_versions,
            )
            tests.append(
                CampaignTestResult(
                    module_id=module.id,
                    artifact_sha256=artifact_sha256,
                    transformed_sha256=transformed_sha256,
                    artifact_path=str(artifact_path),
                    validation_status="verified-valid" if module_validation.valid else "invalid",
                    callback_observations=tuple(callback_observations),
                    processor_results=tuple(processor_results),
                    kind="pdf-module",
                    format_id="pdf",
                    generator=module.id,
                    transform={
                        "level": config.transforms_level,
                        "status": transformed.validity_status,
                        "transformations": list(transformed.transformation_ids),
                        "input_sha256": transformed.input_sha256,
                        "output_sha256": transformed.output_sha256,
                    },
                    input_sha256=transformed.input_sha256,
                    expected_valid=module.manifest.expected_structurally_valid,
                    observed_valid=module_validation.structural.valid,
                    processor_versions=dict(processor_versions),
                    metadata={
                        "category": str(module.manifest.category),
                        "safety_classification": str(module.manifest.safety_classification),
                    },
                )
            )

        try:
            format_tests = _select_format_tests(config)
        except Exception as exc:
            format_tests = ()
            errors.append(f"format-selection: {exc}")
        for test in format_tests:
            if generated_count >= config.max_documents:
                break
            try:
                payload = test.build()
                input_sha256 = sha256_bytes(payload)
                outcome = test.evaluate(payload)
                extension = test.manifest.format_id
                if extension == "jpeg":
                    extension = "jpg"
                elif extension == "markdown":
                    extension = "md"
                elif extension == "text":
                    extension = "txt"
                suffix = extension
                artifact_path = directory / f"{test.id.lower()}.{suffix}"
                write_bytes(artifact_path, payload, max_bytes=50 * 1024 * 1024)
                artifact_sha256 = sha256_bytes(payload)
                processor_results = _processor_results(
                    processor_manager=processor_manager,
                    processor_names=processor_names,
                    artifact_path=artifact_path,
                    format_id=test.manifest.format_id,
                    versions=processor_versions,
                )
                detection = detect_format(payload)
                generated_count += 1
                tests.append(
                    CampaignTestResult(
                        module_id=test.id,
                        artifact_sha256=artifact_sha256,
                        transformed_sha256="",
                        artifact_path=str(artifact_path),
                        validation_status="verified-valid"
                        if outcome.validation.structural.valid
                        else "invalid",
                        callback_observations=(),
                        processor_results=tuple(processor_results),
                        kind="format-test",
                        format_id=test.manifest.format_id,
                        generator=test.manifest.generator_id,
                        transform={
                            "mutation_id": test.manifest.mutation_id,
                            "mutation_seed": test.manifest.mutation_seed,
                        },
                        input_sha256=input_sha256,
                        expected_valid=test.manifest.expected_valid,
                        observed_valid=outcome.validation.structural.valid,
                        processor_versions=dict(processor_versions),
                        metadata={
                            "category": str(test.manifest.category),
                            "safety": str(test.manifest.safety),
                            "detected_format": detection.format_id if detection else None,
                            "risk_level": outcome.validation.security.risk_level,
                            "checks_passed": outcome.passed,
                        },
                    )
                )
            except Exception as exc:
                errors.append(f"{test.id}: {exc}")

    status = "completed" if not errors and tests else "failed"
    ordered_tests = tuple(tests)
    return CampaignResult(
        campaign_id=config.campaign_id,
        status=status,
        tests=ordered_tests,
        errors=tuple(errors),
        generated_count=generated_count,
        completed=True,
        format_summaries=_summarize_formats(ordered_tests),
        metrics=_metrics(ordered_tests, tuple(errors)),
        provenance=_provenance(config, ordered_tests, processor_versions),
    )
