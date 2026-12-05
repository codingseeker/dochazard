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
from dochazard.modules.manifest import ExternalInteraction, ModuleContext
from dochazard.modules.registry import ModuleRegistry
from dochazard.modules.validation import validate_module_artifact
from dochazard.processors import ProcessorManager
from dochazard.transforms.pipeline import apply_pipeline
from dochazard.transforms.registry import get_transformation_registry
from dochazard.utils.filesystem import write_bytes
from dochazard.utils.hashing import sha256_bytes

__all__ = ["run_campaign"]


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
            processor_results: list[dict[str, Any]] = []
            for processor_name in config.processors or ("pdfinfo",):
                result = processor_manager.run(processor_name, str(artifact_path), "info")
                processor_results.append(
                    {
                        "processor": processor_name,
                        "operation": "info",
                        "available": result.available,
                        "returncode": result.returncode,
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                        "timed_out": result.timed_out,
                        "output_exceeded": result.output_exceeded,
                    }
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
                )
            )
    status = "completed" if not errors and tests else "failed"
    return CampaignResult(
        campaign_id=config.campaign_id,
        status=status,
        tests=tuple(tests),
        errors=tuple(errors),
        generated_count=generated_count,
        completed=True,
    )
