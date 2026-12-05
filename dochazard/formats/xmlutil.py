from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from xml.parsers import expat

from dochazard.formats.models import InspectionLimits

__all__ = ["SafeXml", "XmlElement", "attribute", "local_name", "parse_xml"]

_NS_SEPARATOR = " "


class _XmlLimitError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class XmlElement:
    tag: str
    local_name: str
    depth: int
    attributes: Mapping[str, str]
    text: str = ""


@dataclass(frozen=True, slots=True)
class SafeXml:
    well_formed: bool
    error: str | None
    root: str | None
    version: str | None
    encoding: str | None
    doctype: str | None
    elements: tuple[XmlElement, ...]
    element_count: int
    max_depth: int
    attribute_count: int
    text_bytes: int
    entity_names: tuple[str, ...]
    external_entities: int
    has_internal_subset: bool
    processing_instructions: int
    comments: int
    truncated: bool

    def find(self, name: str) -> tuple[XmlElement, ...]:
        target = name.lower()
        return tuple(element for element in self.elements if element.local_name.lower() == target)


def local_name(tag: str) -> str:
    if _NS_SEPARATOR in tag:
        return tag.rsplit(_NS_SEPARATOR, 1)[-1]
    return tag


def attribute(element: XmlElement, name: str) -> str | None:
    target = name.lower()
    for key, value in element.attributes.items():
        key_local = key.rsplit(_NS_SEPARATOR, 1)[-1].lower()
        if key_local == target:
            return value
    return None


class _Builder:
    def __init__(self, limits: InspectionLimits) -> None:
        self.limits = limits
        self.records: list[dict[str, Any]] = []
        self.stack: list[int] = []
        self.root: str | None = None
        self.version: str | None = None
        self.encoding: str | None = None
        self.doctype: str | None = None
        self.entity_names: list[str] = []
        self.external_entities = 0
        self.has_internal_subset = False
        self.processing_instructions = 0
        self.comments = 0
        self.attribute_count = 0
        self.text_bytes = 0
        self.max_depth = 0
        self.truncated = False

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        depth = len(self.stack) + 1
        if depth > self.limits.max_depth:
            raise _XmlLimitError("maximum XML depth exceeded")
        if len(self.records) >= self.limits.max_entries:
            raise _XmlLimitError("maximum XML element count exceeded")
        if self.root is None:
            self.root = tag
        index = len(self.records)
        self.records.append(
            {
                "tag": tag,
                "local_name": local_name(tag),
                "depth": depth,
                "attributes": dict(attributes),
                "text": [],
            }
        )
        self.stack.append(index)
        self.attribute_count += len(attributes)
        self.max_depth = max(self.max_depth, depth)

    def end(self, tag: str) -> None:
        if self.stack:
            self.stack.pop()

    def text(self, value: str) -> None:
        if not self.stack or not value:
            return
        encoded = value.encode("utf-8", "replace")
        if self.text_bytes + len(encoded) > self.limits.max_text_bytes:
            self.truncated = True
            raise _XmlLimitError("maximum XML text budget exceeded")
        self.text_bytes += len(encoded)
        target = self.records[self.stack[-1]]
        chunks = target["text"]
        assert isinstance(chunks, list)
        if sum(len(chunk) for chunk in chunks) < 8192:
            chunks.append(value[:4096])

    def start_doctype(
        self,
        name: str,
        system_id: str | None,
        public_id: str | None,
        has_internal_subset: bool,
    ) -> None:
        parts = [name]
        if public_id:
            parts.append(f'PUBLIC "{public_id}"')
        if system_id:
            parts.append(f'"{system_id}"')
        self.doctype = " ".join(parts)
        self.has_internal_subset = has_internal_subset

    def entity_decl(
        self,
        name: str,
        is_parameter_entity: int,
        value: str | None,
        base: str | None,
        system_id: str | None,
        public_id: str | None,
        notation_name: str | None,
    ) -> None:
        self.entity_names.append(name)
        if system_id or public_id:
            self.external_entities += 1

    def external_entity(
        self,
        context: str | None,
        base: str | None,
        system_id: str | None,
        public_id: str | None,
    ) -> int:
        self.external_entities += 1
        return 0

    def freeze(self, error: str | None) -> SafeXml:
        elements = tuple(
            XmlElement(
                tag=str(record["tag"]),
                local_name=str(record["local_name"]),
                depth=int(record["depth"]),
                attributes=dict(record["attributes"]),
                text="".join(record["text"])[:8192],
            )
            for record in self.records
        )
        return SafeXml(
            well_formed=error is None,
            error=error,
            root=self.root,
            version=self.version,
            encoding=self.encoding,
            doctype=self.doctype,
            elements=elements,
            element_count=len(elements),
            max_depth=self.max_depth,
            attribute_count=self.attribute_count,
            text_bytes=self.text_bytes,
            entity_names=tuple(self.entity_names),
            external_entities=self.external_entities,
            has_internal_subset=self.has_internal_subset,
            processing_instructions=self.processing_instructions,
            comments=self.comments,
            truncated=self.truncated,
        )


def parse_xml(data: bytes, limits: InspectionLimits) -> SafeXml:
    builder = _Builder(limits)
    parser = expat.ParserCreate(namespace_separator=_NS_SEPARATOR)
    parser.buffer_text = True
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.text
    parser.XmlDeclHandler = lambda version, encoding, standalone: _xml_decl(
        builder, version, encoding
    )
    parser.StartDoctypeDeclHandler = builder.start_doctype
    parser.EntityDeclHandler = builder.entity_decl
    parser.ExternalEntityRefHandler = builder.external_entity
    parser.ProcessingInstructionHandler = lambda target, content: _pi(builder)
    parser.CommentHandler = lambda content: _comment(builder)

    error: str | None = None
    try:
        parser.Parse(data, True)
    except _XmlLimitError as exc:
        error = str(exc)
    except expat.ExpatError as exc:
        error = str(exc)
    return builder.freeze(error)


def _xml_decl(builder: _Builder, version: str | None, encoding: str | None) -> None:
    builder.version = version
    builder.encoding = encoding


def _pi(builder: _Builder) -> None:
    builder.processing_instructions += 1


def _comment(builder: _Builder) -> None:
    builder.comments += 1
