from __future__ import annotations

import format_factories as factories

from dochazard.formats import inspect_bytes


def findings(payload: bytes, format_id: str | None = None) -> set[str]:
    report = inspect_bytes(payload, format_id=format_id)
    return {finding.code for finding in report.findings}


def test_docx_structure_and_relationships() -> None:
    report = inspect_bytes(factories.make_docx(external_rel=True, alt_chunk=True))
    assert report.format_id == "docx"
    assert report.metadata["paragraphs"] == 1
    assert report.metadata["tables"] == 1
    assert report.metadata["alt_chunks"] == 1
    assert report.metadata["relationships"] >= 2
    assert report.metadata["external_relationships"] == 1
    assert report.valid
    assert report.entries
    assert any(entry.name == "word/document.xml" for entry in report.entries)
    codes = {finding.code for finding in report.findings}
    assert {"docx-external-relationship", "docx-altchunk"} <= codes


def test_docx_macros_embedded_objects_and_active_fields() -> None:
    report = inspect_bytes(factories.make_docx(macros=True, embedded=True, active_field=True))
    assert report.metadata["macros"] is True
    assert report.metadata["embedded_parts"] == 1
    assert report.metadata["media_parts"] == 1
    assert report.metadata["field_instructions"] == 1
    codes = {finding.code for finding in report.findings}
    assert {"docx-macros", "docx-embedded-object", "docx-active-field"} <= codes


def test_docx_missing_document_part_is_an_error() -> None:
    payload = factories.zip_bytes(
        {
            "[Content_Types].xml": "<Types/>",
            "_rels/.rels": "<Relationships/>",
        }
    )
    report = inspect_bytes(payload, format_id="docx")
    assert not report.valid
    assert "docx-document-part" in {finding.code for finding in report.findings}


def test_docx_malformed_document_part_is_an_error() -> None:
    payload = factories.zip_bytes(
        {
            "[Content_Types].xml": "<Types/>",
            "word/document.xml": "<w:document><w:body>",
        }
    )
    report = inspect_bytes(payload, format_id="docx")
    codes = {finding.code for finding in report.findings}
    assert "office-malformed-part" in codes


def test_pptx_structure_and_objects() -> None:
    report = inspect_bytes(factories.make_pptx(embedded=True, external=True))
    assert report.format_id == "pptx"
    assert report.metadata["slides"] == 1
    assert report.metadata["ole_objects"] == 1
    assert report.metadata["embedded_parts"] == 1
    assert report.metadata["media_parts"] == 1
    assert report.metadata["external_relationships"] == 1
    codes = {finding.code for finding in report.findings}
    assert {"pptx-ole-object", "pptx-embedded-object", "pptx-external-content"} <= codes


def test_pptx_macro_detection() -> None:
    report = inspect_bytes(factories.make_pptx(macro=True))
    assert report.metadata["macros"] is True
    assert "pptx-macros" in {finding.code for finding in report.findings}


def test_pptx_missing_presentation_part() -> None:
    payload = factories.zip_bytes({"[Content_Types].xml": "<Types/>"})
    report = inspect_bytes(payload, format_id="pptx")
    assert "pptx-presentation-part" in {finding.code for finding in report.findings}


def test_xlsx_sheets_formulas_and_defined_names() -> None:
    report = inspect_bytes(factories.make_xlsx(formulas=("SUM(A1:A2)", "AVERAGE(B1:B2)")))
    assert report.format_id == "xlsx"
    assert report.metadata["sheets"] == 1
    assert report.metadata["worksheet_parts"] == 1
    assert report.metadata["formulas"] == 2
    assert report.metadata["defined_names"] == 1
    assert report.metadata["risky_formulas"] == 0
    assert report.valid


def test_xlsx_risky_and_external_formulas() -> None:
    report = inspect_bytes(
        factories.make_xlsx(
            formulas=(
                'WEBSERVICE("https://example.invalid")',
                "[1]Sheet1!A1",
                'HYPERLINK("https://example.invalid","x")',
            )
        )
    )
    assert report.metadata["risky_formulas"] == 2
    assert report.metadata["external_formulas"] == 1
    codes = {finding.code for finding in report.findings}
    assert {"xlsx-risky-formula", "xlsx-external-formula"} <= codes
    formulas = report.structure["formulas"]
    assert len(formulas) == 3
    assert any("WEBSERVICE" in formula["functions"] for formula in formulas)


def test_xlsx_external_links_connections_and_macros() -> None:
    report = inspect_bytes(
        factories.make_xlsx(macro=True, embedded=True, external_links=True, connections=True)
    )
    assert report.metadata["macros"] is True
    assert report.metadata["embedded_parts"] == 1
    assert report.metadata["external_links"] == 1
    assert report.metadata["connections"] == 1
    codes = {finding.code for finding in report.findings}
    assert {
        "xlsx-macros",
        "xlsx-embedded-object",
        "xlsx-external-links",
        "xlsx-connections",
    } <= codes


def test_xlsx_missing_workbook_part() -> None:
    report = inspect_bytes(
        factories.zip_bytes({"[Content_Types].xml": "<Types/>"}), format_id="xlsx"
    )
    assert "xlsx-workbook-part" in {finding.code for finding in report.findings}


def test_odf_document_metadata_and_structure() -> None:
    for kind, expected_mime in (
        ("odt", "application/vnd.oasis.opendocument.text"),
        ("ods", "application/vnd.oasis.opendocument.spreadsheet"),
        ("odp", "application/vnd.oasis.opendocument.presentation"),
    ):
        report = inspect_bytes(factories.make_odf(kind))
        assert report.format_id == kind
        assert report.metadata["mimetype"] == expected_mime
        assert report.metadata["paragraphs"] == 1
        assert report.metadata["tables"] == 1
        assert report.metadata["document_metadata"]["title"] == "Sample"
        assert report.valid


def test_odf_mimetype_mismatch_is_reported() -> None:
    payload = factories.zip_bytes(
        {
            "mimetype": "application/vnd.oasis.opendocument.spreadsheet",
            "content.xml": (
                "<?xml version='1.0'?><office:document-content "
                "xmlns:office='urn:oasis'><office:body/></office:document-content>"
            ),
            "META-INF/manifest.xml": "<manifest/>",
        }
    )
    report = inspect_bytes(payload, format_id="odt")
    assert "odf-mimetype-mismatch" in {finding.code for finding in report.findings}


def test_odf_scripts_embedded_objects_and_external_references() -> None:
    report = inspect_bytes(factories.make_odf("odt", scripts=True, embedded=True, external=True))
    assert report.metadata["scripts"] == 1
    assert report.metadata["embedded_objects"] == 1
    assert report.metadata["macro_parts"] >= 1
    codes = {finding.code for finding in report.findings}
    assert {
        "odf-scripts",
        "odf-embedded-object",
        "odf-external-reference",
        "odf-macros",
    } <= codes


def test_odf_encryption_is_reported() -> None:
    report = inspect_bytes(factories.make_odf("odt", encryption=True))
    assert report.metadata["encrypted"] is True
    assert "odf-encrypted" in {finding.code for finding in report.findings}


def test_epub_metadata_and_resources() -> None:
    report = inspect_bytes(factories.make_epub(scripts=True, remote=True, scripted_property=True))
    assert report.format_id == "epub"
    assert report.metadata["mimetype"] == "application/epub+zip"
    assert report.metadata["rootfile"] == "OEBPS/content.opf"
    assert report.metadata["title"] == "Sample Book"
    assert report.metadata["language"] == "en"
    assert report.metadata["spine_items"] == 1
    assert report.metadata["scripted_documents"] == 1
    assert report.metadata["scripted_items"] == 1
    assert report.metadata["remote_resources"] == 1
    codes = {finding.code for finding in report.findings}
    assert {"epub-script", "epub-scripted", "epub-remote-resources"} <= codes


def test_epub_missing_mimetype_is_an_error() -> None:
    payload = factories.zip_bytes(
        {
            "META-INF/container.xml": (
                "<?xml version='1.0'?><container><rootfiles>"
                "<rootfile full-path='content.opf'/></rootfiles></container>"
            ),
            "content.opf": "<?xml version='1.0'?><package version='3.0'/>",
        }
    )
    report = inspect_bytes(payload, format_id="epub")
    assert "epub-mimetype" in {finding.code for finding in report.findings}


def test_epub_missing_rootfile_is_an_error() -> None:
    payload = factories.zip_bytes(
        {
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": "<?xml version='1.0'?><container/>",
        }
    )
    report = inspect_bytes(payload, format_id="epub")
    assert "epub-rootfile" in {finding.code for finding in report.findings}


def test_epub_encryption_metadata() -> None:
    report = inspect_bytes(factories.make_epub(encryption=True))
    assert report.metadata["encrypted"] is True
    assert "epub-encryption" in {finding.code for finding in report.findings}


def test_office_reports_include_container_entries() -> None:
    for payload in (
        factories.make_docx(),
        factories.make_pptx(),
        factories.make_xlsx(),
        factories.make_odf("odt"),
        factories.make_epub(),
    ):
        report = inspect_bytes(payload)
        assert report.entries
        assert all(entry.name for entry in report.entries)
        assert report.sha256
