from __future__ import annotations

import importlib
from collections.abc import Iterable
from typing import Any

from dochazard.modules.manifest import (
    Module,
    ModuleCategory,
    ModuleContext,
)

__all__ = [
    "ModuleRegistry",
    "ModuleSelectionError",
    "get_registry",
    "register_module",
    "select_modules",
]

_CATEGORY_MODULES = (
    "dochazard.modules.actions",
    "dochazard.modules.annotations",
    "dochazard.modules.javascript",
    "dochazard.modules.forms",
    "dochazard.modules.embedded",
    "dochazard.modules.metadata",
)


class ModuleSelectionError(ValueError):
    pass


class ModuleRegistry:
    def __init__(self) -> None:
        self._modules: dict[str, Module] = {}

    def register(self, module: Module) -> None:
        if module.id in self._modules:
            raise ValueError(f"duplicate module id: {module.id}")
        self._modules[module.id] = module

    def register_many(self, modules: Iterable[Module]) -> None:
        for module in modules:
            self.register(module)

    def get(self, module_id: str) -> Module:
        module = self._modules.get(module_id)
        if module is None:
            raise ModuleSelectionError(f"unknown module id: {module_id}")
        return module

    def all(self) -> tuple[Module, ...]:
        return tuple(self._modules[key] for key in sorted(self._modules))

    def list(
        self,
        *,
        category: str | ModuleCategory | None = None,
    ) -> tuple[Module, ...]:
        modules = self.all()
        if category is None:
            return modules
        try:
            selected = ModuleCategory(category)
        except ValueError as exc:
            raise ModuleSelectionError(f"unknown module category: {category}") from exc
        return tuple(module for module in modules if module.category == selected)

    def categories(self) -> tuple[str, ...]:
        return tuple(sorted({str(module.category) for module in self._modules.values()}))

    def select(
        self,
        module_ids: Iterable[str] = (),
        *,
        category: str | ModuleCategory | None = None,
        all_modules: bool = False,
        exclude: Iterable[str] = (),
    ) -> tuple[Module, ...]:
        ids = list(module_ids)
        excluded = set(exclude)
        modes = sum((bool(ids), category is not None, all_modules))
        if modes > 1:
            raise ModuleSelectionError("choose only one of --module, --category or --all")
        if all_modules:
            selected = self.all()
        elif category is not None:
            selected = self.list(category=category)
        elif ids:
            selected = tuple(self.get(module_id) for module_id in ids)
        else:
            raise ModuleSelectionError("no module selection was provided")
        if excluded:
            unknown = sorted(excluded - {module.id for module in self.all()})
            if unknown:
                raise ModuleSelectionError(f"unknown module id(s) to exclude: {', '.join(unknown)}")
            selected = tuple(module for module in selected if module.id not in excluded)
        if not selected:
            raise ModuleSelectionError("module selection is empty after exclusions")
        return selected

    def missing_configuration(
        self,
        module: Module,
        context: ModuleContext,
    ) -> tuple[str, ...]:
        missing: list[str] = []
        for key in module.manifest.required_configuration:
            if key == "external_target":
                if not context.external_target:
                    missing.append(key)
            elif key not in context.parameters:
                missing.append(key)
        return tuple(missing)

    def summary(self) -> dict[str, Any]:
        return {
            "count": len(self._modules),
            "categories": list(self.categories()),
            "modules": [module.to_dict() for module in self.all()],
        }


_REGISTRY = ModuleRegistry()
_LOADED = False


def _load_category_modules() -> None:
    global _LOADED
    if _LOADED:
        return
    for module_name in _CATEGORY_MODULES:
        imported = importlib.import_module(module_name)
        modules = getattr(imported, "MODULES", ())
        _REGISTRY.register_many(modules)
    _LOADED = True


def get_registry() -> ModuleRegistry:
    _load_category_modules()
    return _REGISTRY


def register_module(module: Module) -> Module:
    _REGISTRY.register(module)
    return module


def select_modules(
    module_ids: Iterable[str] = (),
    *,
    category: str | ModuleCategory | None = None,
    all_modules: bool = False,
    exclude: Iterable[str] = (),
) -> tuple[Module, ...]:
    return get_registry().select(
        module_ids,
        category=category,
        all_modules=all_modules,
        exclude=exclude,
    )
