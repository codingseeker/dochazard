from __future__ import annotations

from collections.abc import Mapping

from dochazard.testing.generators import GENERATORS, GenerationContext, generate

__all__ = [
    "SAFE_FIXTURES",
    "fixture_for",
    "fixture_ids",
    "fixture_summary",
    "generate_all",
]

SAFE_FIXTURES: dict[str, str] = {
    "pdf": "baseline-pdf",
    "png": "baseline-png",
    "jpeg": "baseline-jpeg",
    "gif": "baseline-gif",
    "webp": "baseline-webp",
    "tiff": "baseline-tiff",
    "bmp": "baseline-bmp",
    "txt": "baseline-txt",
    "markdown": "baseline-markdown",
    "html": "baseline-html",
    "xml": "baseline-xml",
    "svg": "baseline-svg",
    "rtf": "baseline-rtf",
    "docx": "baseline-docx",
    "pptx": "baseline-pptx",
    "xlsx": "baseline-xlsx",
    "odt": "baseline-odt",
    "ods": "baseline-ods",
    "odp": "baseline-odp",
    "epub": "baseline-epub",
    "gzip": "baseline-gzip",
    "tar": "baseline-tar",
}


def fixture_ids() -> tuple[str, ...]:
    return tuple(sorted(SAFE_FIXTURES))


def fixture_for(
    format_id: str,
    *,
    seed: int = 0,
    title: str = "DocHazard sample",
    text: str = "",
    external_target: str | None = "https://example.invalid/dochazard",
) -> bytes:
    generator_id = SAFE_FIXTURES.get(format_id)
    if generator_id is None:
        raise KeyError(f"no safe fixture is registered for format: {format_id}")
    context = GenerationContext(
        seed=seed,
        title=title,
        text=text,
        external_target=external_target,
    )
    return generate(generator_id, context)


def generate_all(
    *,
    seed: int = 0,
    title: str = "DocHazard sample",
    text: str = "",
    external_target: str | None = "https://example.invalid/dochazard",
) -> dict[str, bytes]:
    return {
        format_id: fixture_for(
            format_id,
            seed=seed,
            title=title,
            text=text,
            external_target=external_target,
        )
        for format_id in fixture_ids()
    }


def fixture_summary() -> Mapping[str, str]:
    return {
        format_id: generator_id
        for format_id, generator_id in sorted(SAFE_FIXTURES.items())
        if generator_id in GENERATORS
    }
