from __future__ import annotations

import importlib
from collections.abc import Iterable

from dochazard.transforms.base import Transformation

__all__ = [
    "TransformationRegistry",
    "TransformationSelectionError",
    "get_transformation_registry",
    "select_transformations",
]

_MODULES = (
    "dochazard.transforms.encoding",
    "dochazard.transforms.whitespace",
    "dochazard.transforms.structure",
    "dochazard.transforms.compression",
    "dochazard.transforms.malformed",
)


class TransformationSelectionError(ValueError):
    pass


class TransformationRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Transformation] = {}

    def register(self, transformation: Transformation) -> None:
        if transformation.id in self._items:
            raise ValueError(f"duplicate transformation id: {transformation.id}")
        self._items[transformation.id] = transformation

    def register_many(self, items: Iterable[Transformation]) -> None:
        for item in items:
            self.register(item)

    def get(self, transformation_id: str) -> Transformation:
        item = self._items.get(transformation_id)
        if item is None:
            raise TransformationSelectionError(f"unknown transformation id: {transformation_id}")
        return item

    def all(self) -> tuple[Transformation, ...]:
        return tuple(self._items[key] for key in sorted(self._items))

    def at_level(self, level: int) -> tuple[Transformation, ...]:
        if not 0 <= level <= 4:
            raise TransformationSelectionError("transformation level must be 0-4")
        return tuple(item for item in self.all() if item.manifest.level <= level)

    def pipeline_for_level(self, level: int) -> tuple[Transformation, ...]:
        if not 0 <= level <= 4:
            raise TransformationSelectionError("transformation level must be 0-4")
        if level == 0:
            return (self.get("identity"),)
        if level == 1:
            return (
                self.get("name-encoding-hex"),
                self.get("string-encoding-hex"),
                self.get("whitespace-pretty"),
            )
        if level == 2:
            return (
                self.get("renumber-objects"),
                self.get("dictionary-order"),
                self.get("name-encoding-hex"),
                self.get("string-encoding-hex"),
                self.get("whitespace-pretty"),
                self.get("object-order"),
            )
        if level == 3:
            return (
                self.get("renumber-objects"),
                self.get("flate-compression"),
                self.get("dictionary-order"),
                self.get("name-encoding-hex"),
                self.get("string-encoding-hex"),
                self.get("whitespace-pretty"),
                self.get("object-order"),
            )
        return (
            self.get("renumber-objects"),
            self.get("flate-compression"),
            self.get("dictionary-order"),
            self.get("name-encoding-hex"),
            self.get("string-encoding-hex"),
            self.get("whitespace-pretty"),
            self.get("object-order"),
            self.get("malformed-stream-length"),
        )

    def select(
        self,
        transformation_ids: Iterable[str] = (),
        *,
        level: int | None = None,
    ) -> tuple[Transformation, ...]:
        ids = list(transformation_ids)
        if ids and level is not None:
            raise TransformationSelectionError("choose either --transform or --level, not both")
        if ids:
            return tuple(self.get(item) for item in ids)
        if level is None:
            return self.pipeline_for_level(0)
        return self.pipeline_for_level(level)

    def summary(self) -> dict[str, object]:
        return {
            "count": len(self._items),
            "transformations": [item.to_dict() for item in self.all()],
        }


_REGISTRY = TransformationRegistry()
_LOADED = False


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    for module_name in _MODULES:
        module = importlib.import_module(module_name)
        items = getattr(module, "MODULES", ())
        _REGISTRY.register_many(items)
    _LOADED = True


def get_transformation_registry() -> TransformationRegistry:
    _load()
    return _REGISTRY


def select_transformations(
    transformation_ids: Iterable[str] = (),
    *,
    level: int | None = None,
) -> tuple[Transformation, ...]:
    return get_transformation_registry().select(transformation_ids, level=level)
