from __future__ import annotations

from dochazard.transforms.base import Transformation, TransformationManifest, TransformState

__all__ = ["MODULES"]


def _set_pretty(state: TransformState) -> None:
    state.set_options(spacing="pretty")


MODULES = (
    Transformation(
        manifest=TransformationManifest(
            id="whitespace-pretty",
            name="Pretty whitespace",
            description="Adds deterministic newlines and indentation between PDF tokens.",
            level=1,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Token boundaries and stream bytes are preserved.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("whitespace",),
        ),
        document_transform=lambda document, state, seed: _set_pretty(state),
    ),
)
