from __future__ import annotations

import re

import pytest

from dochazard.core.loader import PdfLoadError, load_pdf
from dochazard.core.objects import PdfDictionary, PdfName, PdfNumber, PdfString
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf


@pytest.fixture
def source() -> bytes:
    return generate_minimal_pdf(DocumentSpec(seed=7))


def test_load_pdf_roundtrips_foundation_document(source: bytes) -> None:
    loaded = load_pdf(source)
    assert loaded.version == "1.7"
    assert loaded.root.object_number == 5
    assert loaded.info is not None
    assert loaded.info.object_number == 6
    assert loaded.file_id is not None
    assert len(loaded.file_id) == 16
    assert set(loaded.objects) == {1, 2, 3, 4, 5, 6}
    assert loaded.to_document().to_bytes() == source


def test_load_pdf_preserves_trailer_extras() -> None:
    loaded = load_pdf(generate_minimal_pdf(DocumentSpec(seed=1)))
    document = loaded.to_document()
    document.trailer_extra[b"DocHazardTest"] = PdfString.from_text("marker")
    data = document.to_bytes()
    reloaded = load_pdf(data)
    marker = reloaded.trailer_extra[b"DocHazardTest"]
    assert isinstance(marker, PdfString)
    assert marker.data == b"marker"


def test_load_pdf_exposes_object_graph(source: bytes) -> None:
    loaded = load_pdf(source)
    catalog = loaded.objects[loaded.root.object_number].value
    assert isinstance(catalog, PdfDictionary)
    assert catalog.get("Type") == PdfName(b"Catalog")
    pages_ref = catalog.get("Pages")
    assert pages_ref is not None
    pages = loaded.objects[pages_ref.object_number].value
    assert isinstance(pages, PdfDictionary)
    assert pages.get("Count") == PdfNumber(1)


def test_load_pdf_rejects_non_bytes() -> None:
    with pytest.raises(TypeError):
        load_pdf("not bytes")  # type: ignore[arg-type]


def test_load_pdf_rejects_missing_header() -> None:
    with pytest.raises(PdfLoadError, match="PDF header"):
        load_pdf(b"not a pdf")


def test_load_pdf_rejects_size_limit(source: bytes) -> None:
    with pytest.raises(PdfLoadError, match="limit"):
        load_pdf(source, max_bytes=10)


def test_load_pdf_rejects_encryption(source: bytes) -> None:
    data = source.replace(b"trailer\n<<", b"trailer\n<< /Encrypt null", 1)
    with pytest.raises(PdfLoadError, match="encrypted"):
        load_pdf(data)


def test_load_pdf_rejects_incremental_updates(source: bytes) -> None:
    data = source.replace(b"trailer\n<<", b"trailer\n<< /Prev 1", 1)
    with pytest.raises(PdfLoadError, match="incremental"):
        load_pdf(data)


def test_load_pdf_rejects_xref_streams(source: bytes) -> None:
    data = source.replace(b"trailer\n<<", b"trailer\n<< /XRefStm 1", 1)
    with pytest.raises(PdfLoadError, match="cross-reference streams"):
        load_pdf(data)


def test_load_pdf_rejects_non_reference_root(source: bytes) -> None:
    data = source.replace(b"/Root 5 0 R", b"/Root null")
    with pytest.raises(PdfLoadError, match="/Root"):
        load_pdf(data)


def test_load_pdf_rejects_non_reference_info(source: bytes) -> None:
    data = source.replace(b"/Info 6 0 R", b"/Info null")
    with pytest.raises(PdfLoadError, match="/Info"):
        load_pdf(data)


def test_load_pdf_rejects_bad_file_id(source: bytes) -> None:
    data = re.sub(rb"/ID \[.*?\]", b"/ID [<00>]", source, count=1)
    assert data != source
    with pytest.raises(PdfLoadError, match="/ID"):
        load_pdf(data)


def test_load_pdf_rejects_object_offset_outside_file(source: bytes) -> None:
    data = re.sub(
        rb"(?m)^(\d{10}) 00000 n",
        b"9999999999 00000 n",
        source,
        count=1,
    )
    assert data != source
    with pytest.raises(PdfLoadError):
        load_pdf(data)


def test_load_pdf_rejects_mismatched_object_number(source: bytes) -> None:
    data = source.replace(b"5 0 obj\n", b"9 0 obj\n", 1)
    with pytest.raises(PdfLoadError):
        load_pdf(data)
