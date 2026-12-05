from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dochazard import __version__
from dochazard.core.document import PdfDocument
from dochazard.core.objects import (
    PdfArray,
    PdfDictionary,
    PdfName,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfString,
)
from dochazard.core.streams import text_content_stream
from dochazard.utils.identifiers import file_id_bytes

__all__ = ["DocumentAssembly", "create_module_document"]


@dataclass(slots=True)
class DocumentAssembly:
    document: PdfDocument
    pages_ref: PdfReference
    pages: PdfDictionary
    catalog_ref: PdfReference
    catalog: PdfDictionary
    info_ref: PdfReference
    info: PdfDictionary
    font_ref: PdfReference
    page_refs: list[PdfReference] = field(default_factory=list)
    page_dicts: list[PdfDictionary] = field(default_factory=list)

    def add_page(
        self,
        lines: list[str] | tuple[str, ...],
        *,
        page_size: tuple[int, int] = (612, 792),
    ) -> tuple[PdfReference, PdfDictionary]:
        content = text_content_stream(list(lines))
        content_ref = self.document.add_object(content)
        page = PdfDictionary(
            {
                b"Type": PdfName(b"Page"),
                b"MediaBox": PdfArray(
                    [
                        PdfNumber(0),
                        PdfNumber(0),
                        PdfNumber(page_size[0]),
                        PdfNumber(page_size[1]),
                    ]
                ),
                b"Resources": PdfDictionary({b"Font": PdfDictionary({b"F1": self.font_ref})}),
                b"Contents": content_ref,
            }
        )
        page_ref = self.document.add_object(page)
        page[b"Parent"] = self.pages_ref
        kids = self.pages.get("Kids")
        if not isinstance(kids, PdfArray):
            raise RuntimeError("page tree is missing its /Kids array")
        kids.append(page_ref)
        self.pages[b"Count"] = PdfNumber(len(self.page_refs) + 1)
        self.page_refs.append(page_ref)
        self.page_dicts.append(page)
        return page_ref, page

    def add_annotation(
        self,
        page_ref: PdfReference,
        annotation: PdfDictionary,
        *,
        set_parent: bool = True,
    ) -> PdfReference:
        if set_parent and b"P" not in annotation:
            annotation[b"P"] = page_ref
        annotation_ref = self.document.add_object(annotation)
        page = self.page_dict(page_ref)
        annots = page.get("Annots")
        if not isinstance(annots, PdfArray):
            annots = PdfArray([])
            page[b"Annots"] = annots
        annots.append(annotation_ref)
        return annotation_ref

    def page_dict(self, page_ref: PdfReference) -> PdfDictionary:
        for candidate_ref, page in zip(self.page_refs, self.page_dicts, strict=True):
            if candidate_ref == page_ref:
                return page
        raise KeyError(f"unknown page reference {page_ref}")

    def add_object(self, value: object) -> PdfReference:
        return self.document.add_object(value)

    def add_stream(
        self,
        data: bytes,
        dictionary: PdfDictionary | dict[str | bytes, Any] | None = None,
    ) -> PdfReference:
        return self.document.add_stream(data, dictionary=dictionary)

    def set_catalog_entry(self, key: str | bytes, value: object) -> None:
        self.catalog[key] = value

    def set_info_entry(self, key: str | bytes, value: object) -> None:
        self.info[key] = value

    def add_name_tree(
        self,
        key: str | bytes,
        names: list[tuple[str, PdfReference]],
    ) -> PdfReference:
        pairs: list[PdfObject] = []
        for name, reference in names:
            pairs.append(PdfString.from_text(name))
            pairs.append(reference)
        tree = PdfDictionary({b"Names": PdfArray(pairs)})
        tree_ref = self.document.add_object(tree)
        names_dictionary = PdfDictionary()
        names_dictionary[key] = tree_ref
        self.catalog[b"Names"] = names_dictionary
        return tree_ref

    def add_embedded_file(
        self,
        name: str,
        data: bytes,
        *,
        mime_type: str = "application/octet-stream",
        description: str | None = None,
        display_name: str | None = None,
        name_tree: bool = True,
    ) -> tuple[PdfReference, PdfReference]:
        stream_ref = self.add_stream(
            data,
            PdfDictionary(
                {
                    b"Type": PdfName(b"EmbeddedFile"),
                    b"Subtype": PdfName(mime_type.encode("ascii")),
                    b"Params": PdfDictionary({b"Size": PdfNumber(len(data))}),
                }
            ),
        )
        filespec = PdfDictionary(
            {
                b"Type": PdfName(b"Filespec"),
                b"F": PdfString.from_text(name),
                b"UF": PdfString.from_text(display_name or name),
                b"EF": PdfDictionary({b"F": stream_ref}),
            }
        )
        if description is not None:
            filespec[b"Desc"] = PdfString.from_text(description)
        filespec_ref = self.add_object(filespec)
        if name_tree:
            existing = self.catalog.get("Names")
            if isinstance(existing, PdfDictionary):
                embedded = existing.get("EmbeddedFiles")
                if isinstance(embedded, PdfReference):
                    tree_obj = self.document.object(embedded).value
                    if isinstance(tree_obj, PdfDictionary):
                        tree_names = tree_obj.get("Names")
                        if isinstance(tree_names, PdfArray):
                            tree_names.append(PdfString.from_text(name))
                            tree_names.append(filespec_ref)
                            return filespec_ref, stream_ref
            self.add_name_tree("EmbeddedFiles", [(name, filespec_ref)])
        return filespec_ref, stream_ref

    def add_xmp_metadata(self, xml: bytes) -> PdfReference:
        metadata_ref = self.add_stream(
            xml,
            PdfDictionary(
                {
                    b"Type": PdfName(b"Metadata"),
                    b"Subtype": PdfName(b"XML"),
                }
            ),
        )
        self.catalog[b"Metadata"] = metadata_ref
        return metadata_ref

    def ensure_acroform(self) -> PdfDictionary:
        existing = self.catalog.get("AcroForm")
        if isinstance(existing, PdfDictionary):
            return existing
        if isinstance(existing, PdfReference):
            resolved = self.document.object(existing).value
            if isinstance(resolved, PdfDictionary):
                return resolved
        form = PdfDictionary(
            {
                b"Fields": PdfArray([]),
                b"DA": PdfString.from_text("/Helv 10 Tf 0 g"),
                b"DR": PdfDictionary({b"Font": PdfDictionary({b"Helv": self.font_ref})}),
            }
        )
        form_ref = self.add_object(form)
        self.catalog[b"AcroForm"] = form_ref
        return form

    def add_form_field(
        self,
        page_ref: PdfReference,
        field_name: str,
        *,
        value: str = "",
        rect: tuple[float, float, float, float] = (72, 620, 300, 650),
        field_type: str = "Tx",
        extra: dict[str | bytes, Any] | None = None,
    ) -> PdfReference:
        field = PdfDictionary(
            {
                b"Type": PdfName(b"Annot"),
                b"Subtype": PdfName(b"Widget"),
                b"FT": PdfName(field_type.encode("ascii")),
                b"T": PdfString.from_text(field_name),
                b"V": PdfString.from_text(value),
                b"Rect": PdfArray([PdfNumber(coordinate) for coordinate in rect]),
                b"F": PdfNumber(4),
                b"Ff": PdfNumber(0),
            }
        )
        for key, item in (extra or {}).items():
            field[key] = item
        field_ref = self.add_annotation(page_ref, field)
        form = self.ensure_acroform()
        fields = form.get("Fields")
        if not isinstance(fields, PdfArray):
            fields = PdfArray([])
            form[b"Fields"] = fields
        fields.append(field_ref)
        return field_ref

    def finish(self) -> bytes:
        return self.document.to_bytes()


def create_module_document(
    module_id: str,
    module_name: str,
    description: str,
    *,
    seed: int = 0,
    version: str = "1.7",
    body_lines: tuple[str, ...] = (),
) -> DocumentAssembly:
    document = PdfDocument(
        version=version,
        file_id=file_id_bytes(seed, module_id, module_name),
    )

    font = PdfDictionary(
        {
            b"Type": PdfName(b"Font"),
            b"Subtype": PdfName(b"Type1"),
            b"BaseFont": PdfName(b"Helvetica"),
            b"Encoding": PdfName(b"WinAnsiEncoding"),
        }
    )
    font_ref = document.add_object(font)

    pages = PdfDictionary(
        {
            b"Type": PdfName(b"Pages"),
            b"Kids": PdfArray([]),
            b"Count": PdfNumber(0),
        }
    )
    pages_ref = document.add_object(pages)

    catalog = PdfDictionary(
        {
            b"Type": PdfName(b"Catalog"),
            b"Pages": pages_ref,
        }
    )
    catalog_ref = document.add_object(catalog)

    info = PdfDictionary(
        {
            b"Title": PdfString.from_text(f"DocHazard {module_id}"),
            b"Author": PdfString.from_text("DocHazard"),
            b"Subject": PdfString.from_text(module_name),
            b"Creator": PdfString.from_text(f"DocHazard {__version__}"),
            b"Producer": PdfString.from_text(f"DocHazard {__version__}"),
            b"DocHazardSeed": PdfString.from_text(str(seed)),
            b"DocHazardVersion": PdfString.from_text(__version__),
            b"DocHazardModule": PdfString.from_text(module_id),
            b"DocHazardModuleName": PdfString.from_text(module_name),
        }
    )
    info_ref = document.add_object(info)

    assembly = DocumentAssembly(
        document=document,
        pages_ref=pages_ref,
        pages=pages,
        catalog_ref=catalog_ref,
        catalog=catalog,
        info_ref=info_ref,
        info=info,
        font_ref=font_ref,
    )

    content = [f"{module_id}: {module_name}", description, *body_lines]
    assembly.add_page(content)

    document.set_root(catalog_ref)
    document.set_info(info_ref)
    return assembly
