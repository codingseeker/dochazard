from __future__ import annotations

import socket
import subprocess

import pytest

from dochazard.core.loader import load_pdf
from dochazard.core.validation import validate_pdf_bytes
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.modules.manifest import ModuleContext, SafetyClassification
from dochazard.modules.registry import (
    ModuleRegistry,
    ModuleSelectionError,
    get_registry,
    select_modules,
)
from dochazard.modules.validation import validate_module_artifact
from dochazard.utils.hashing import sha256_bytes

EXPECTED_CATEGORIES = (
    "actions",
    "annotations",
    "embedded-content",
    "forms",
    "javascript",
    "metadata",
)


@pytest.fixture(scope="module")
def registry() -> ModuleRegistry:
    return get_registry()


def test_registry_loads_every_category(registry: ModuleRegistry) -> None:
    assert registry.categories() == EXPECTED_CATEGORIES
    assert len(registry.all()) == 40


def test_module_ids_are_unique_and_sorted(registry: ModuleRegistry) -> None:
    modules = registry.all()
    ids = [module.id for module in modules]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))


def test_every_module_has_complete_metadata(registry: ModuleRegistry) -> None:
    for module in registry.all():
        manifest = module.manifest
        assert manifest.id == module.id
        assert manifest.name.strip()
        assert manifest.description.strip()
        assert manifest.target_feature.strip()
        assert manifest.expected_document_behavior.strip()
        assert manifest.expected_security_behavior.strip()
        assert manifest.references
        assert manifest.version == "0.3.0"
        assert manifest.category == module.category
        assert manifest.expected_structurally_valid is True
        payload = manifest.to_dict()
        assert payload["safety_classification"] in {
            "passive",
            "controlled",
            "external-interaction",
            "malformed-feature",
        }
        assert payload["external_interaction"] in {
            "none",
            "optional",
            "required-when-opened",
        }


def test_category_counts(registry: ModuleRegistry) -> None:
    counts = {category: len(registry.list(category=category)) for category in EXPECTED_CATEGORIES}
    assert counts == {
        "actions": 8,
        "annotations": 6,
        "embedded-content": 6,
        "forms": 6,
        "javascript": 8,
        "metadata": 6,
    }


def test_every_module_generates_a_distinct_valid_artifact(
    registry: ModuleRegistry,
) -> None:
    hashes: dict[str, bytes] = {}
    for module in registry.all():
        data = module.build(ModuleContext(seed=7))
        validation = validate_module_artifact(module, data)
        assert validation.valid, module.id
        assert validation.structural.valid, module.id
        assert validation.errors == (), module.id
        assert validation.module_id == module.id
        digest = sha256_bytes(data)
        assert digest not in hashes, f"{module.id} duplicates {hashes.get(digest)}"
        hashes[digest] = data


def test_every_module_is_deterministic(registry: ModuleRegistry) -> None:
    for module in registry.all():
        context = ModuleContext(seed=19)
        assert module.build(context) == module.build(context)


def test_every_module_changes_with_seed(registry: ModuleRegistry) -> None:
    for module in registry.all():
        first = module.build(ModuleContext(seed=1))
        second = module.build(ModuleContext(seed=2))
        assert first != second, module.id


def test_every_module_artifact_has_module_marker(
    registry: ModuleRegistry,
) -> None:
    for module in registry.all():
        loaded = load_pdf(module.build(ModuleContext(seed=3)))
        info = loaded.objects[loaded.info.object_number].value
        assert hasattr(info, "get")
        marker = info.get("DocHazardModule")
        assert getattr(marker, "data", None) == module.id.encode("utf-8")


def test_feature_validation_detects_wrong_artifact(
    registry: ModuleRegistry,
) -> None:
    module = registry.get("PDF-ACTION-001")
    other = registry.get("PDF-ACTION-002")
    result = validate_module_artifact(module, other.build(ModuleContext(seed=0)))
    assert result.valid is False
    codes = {check.code for check in result.errors}
    assert "module-marker" in codes


def test_malformed_modules_are_structurally_valid_but_classified(
    registry: ModuleRegistry,
) -> None:
    malformed = [
        module
        for module in registry.all()
        if module.manifest.safety_classification == SafetyClassification.MALFORMED_FEATURE
    ]
    assert {module.id for module in malformed} == {
        "PDF-ANNOTATION-006",
        "PDF-EMBED-006",
        "PDF-FORM-006",
        "PDF-METADATA-004",
    }
    for module in malformed:
        data = module.build(ModuleContext(seed=0))
        assert validate_pdf_bytes(data).valid
        result = validate_module_artifact(module, data)
        assert result.valid


def test_validation_rejects_document_without_marker(
    registry: ModuleRegistry,
) -> None:
    module = registry.get("PDF-ACTION-001")
    result = validate_module_artifact(
        module,
        generate_minimal_pdf(DocumentSpec(seed=1)),
    )
    assert result.valid is False
    assert any(check.code == "module-marker" for check in result.errors)


def test_external_target_override_is_recorded() -> None:
    registry = get_registry()
    module = registry.get("PDF-ACTION-001")
    target = "https://callback.example.invalid/action-1"
    data = module.build(ModuleContext(seed=0, external_target=target))
    assert target.encode("utf-8") in data
    assert b"example.invalid" in data


def test_default_external_targets_use_reserved_domain() -> None:
    registry = get_registry()
    for module_id in (
        "PDF-ACTION-001",
        "PDF-ACTION-006",
        "PDF-ACTION-008",
        "PDF-FORM-003",
    ):
        module = registry.get(module_id)
        data = module.build(ModuleContext(seed=0))
        assert b"https://example.invalid/dochazard/" in data, module.id


def test_generation_performs_no_network_or_subprocess_work(
    registry: ModuleRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def blocked(*args: object, **kwargs: object) -> None:
        raise AssertionError("generation attempted external interaction")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(subprocess, "Popen", blocked)
    monkeypatch.setattr(subprocess, "run", blocked)
    monkeypatch.setattr(subprocess, "call", blocked)
    monkeypatch.setattr(subprocess, "check_call", blocked)
    monkeypatch.setattr(subprocess, "check_output", blocked)
    for module in registry.all():
        assert module.build(ModuleContext(seed=0))


def test_registry_filtering_and_selection(registry: ModuleRegistry) -> None:
    actions = registry.list(category="actions")
    assert len(actions) == 8
    assert all(module.category == "actions" for module in actions)
    selected = registry.select(["PDF-ACTION-001", "PDF-JS-001"])
    assert [module.id for module in selected] == ["PDF-ACTION-001", "PDF-JS-001"]
    assert len(registry.select(all_modules=True)) == 40
    assert len(registry.select(category="actions", exclude=["PDF-ACTION-001"])) == 7
    assert select_modules(category="metadata") == registry.list(category="metadata")


def test_registry_rejects_invalid_selection(registry: ModuleRegistry) -> None:
    with pytest.raises(ModuleSelectionError):
        registry.get("PDF-MISSING-001")
    with pytest.raises(ModuleSelectionError):
        registry.list(category="ssrf")
    with pytest.raises(ModuleSelectionError):
        registry.select(["PDF-ACTION-001"], category="actions")
    with pytest.raises(ModuleSelectionError):
        registry.select()
    with pytest.raises(ModuleSelectionError):
        registry.select(all_modules=True, exclude=["PDF-MISSING-001"])
    with pytest.raises(ModuleSelectionError):
        registry.select(["PDF-ACTION-001"], exclude=["PDF-ACTION-001"])
    with pytest.raises(ValueError):
        registry.register(registry.get("PDF-ACTION-001"))


def test_registry_rejects_duplicate_ids() -> None:
    registry = ModuleRegistry()
    module = get_registry().get("PDF-ACTION-001")
    registry.register(module)
    with pytest.raises(ValueError):
        registry.register(module)


def test_registry_summary(registry: ModuleRegistry) -> None:
    summary = registry.summary()
    assert summary["count"] == 40
    assert summary["categories"] == list(EXPECTED_CATEGORIES)
    modules = summary["modules"]
    assert isinstance(modules, list)
    assert len(modules) == 40


def test_external_interaction_modules_are_marked(registry: ModuleRegistry) -> None:
    external = {
        module.id
        for module in registry.all()
        if str(module.manifest.external_interaction) == "optional"
    }
    assert {
        "PDF-ACTION-001",
        "PDF-ACTION-005",
        "PDF-ACTION-006",
        "PDF-ACTION-008",
        "PDF-FORM-003",
    } <= external


def test_all_module_artifacts_have_pages(registry: ModuleRegistry) -> None:
    for module in registry.all():
        loaded = load_pdf(module.build(ModuleContext(seed=0)))
        root = loaded.objects[loaded.root.object_number].value
        assert hasattr(root, "get")
        pages_ref = root.get("Pages")
        pages = loaded.objects[pages_ref.object_number].value
        kids = pages.get("Kids")
        assert isinstance(getattr(kids, "items", None), list)
        assert kids.items


def test_module_ids_match_categories(registry: ModuleRegistry) -> None:
    prefixes = {
        "actions": "PDF-ACTION-",
        "annotations": "PDF-ANNOTATION-",
        "embedded-content": "PDF-EMBED-",
        "forms": "PDF-FORM-",
        "javascript": "PDF-JS-",
        "metadata": "PDF-METADATA-",
    }
    for module in registry.all():
        assert module.id.startswith(prefixes[str(module.category)])


def test_iterating_registry_is_order_independent() -> None:
    registry = get_registry()
    orders = [tuple(module.id for module in registry.all()) for _ in range(3)]
    assert orders[0] == orders[1] == orders[2]


def test_no_module_returns_empty_bytes(registry: ModuleRegistry) -> None:
    for module in registry.all():
        data = module.build(ModuleContext(seed=0))
        assert data.startswith(b"%PDF-")
        assert data.endswith(b"%%EOF\n")


def test_module_context_rejects_negative_seed() -> None:
    with pytest.raises(ValueError):
        ModuleContext(seed=-1)


def test_module_check_requires_code_and_message() -> None:
    from dochazard.modules.manifest import ModuleCheck

    with pytest.raises(ValueError):
        ModuleCheck(code="", message="x", passed=True)
    with pytest.raises(ValueError):
        ModuleCheck(code="x", message="", passed=True)
    with pytest.raises(ValueError):
        ModuleCheck(code="x", message="x", passed=True, severity="fatal")
