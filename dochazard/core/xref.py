"""Classic cross-reference table construction and parsing."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from dochazard.core.objects import PdfDictionary, PdfNumber
from dochazard.core.parser import Parser, PdfParseError
from dochazard.core.trailer import MAX_XREF_OFFSET

__all__ = [
    "XrefEntry",
    "XrefTable",
    "build_xref_table",
    "find_startxref",
    "parse_xref",
]


@dataclass(frozen=True, slots=True)
class XrefEntry:
    """One entry in a classic cross-reference table."""

    offset: int
    generation: int
    in_use: bool

    def __post_init__(self) -> None:
        if self.offset < 0:
            raise ValueError("xref offset cannot be negative")
        if self.offset > MAX_XREF_OFFSET:
            raise ValueError("xref offset is larger than a classic xref entry can represent")
        if not 0 <= self.generation <= 65535:
            raise ValueError("xref generation must be between 0 and 65535")


@dataclass(frozen=True, slots=True)
class XrefTable:
    """Parsed classic xref table and its trailer."""

    entries: dict[int, XrefEntry]
    trailer: PdfDictionary
    start_offset: int

    @property
    def size(self) -> int | None:
        value = self.trailer.get("Size")
        if isinstance(value, PdfNumber) and value.is_integer:
            return int(value.value)
        return None

    @property
    def in_use(self) -> dict[int, XrefEntry]:
        return {number: entry for number, entry in self.entries.items() if entry.in_use}


def _validate_object_number(number: int, size: int) -> None:
    if isinstance(number, bool) or not isinstance(number, int):
        raise ValueError("xref object numbers must be integers")
    if not 1 <= number < size:
        raise ValueError(f"xref object number {number} is outside the table size {size}")


def build_xref_table(
    offsets: Mapping[int, int],
    *,
    size: int,
    generations: Mapping[int, int] | None = None,
) -> bytes:
    """Build a single-section classic xref table.

    ``offsets`` maps in-use object numbers to byte offsets.  Missing object
    numbers are written as free entries and linked through the free list, with
    object 0 as its head.
    """

    if size < 1:
        raise ValueError("xref size must be >= 1")
    generations = generations or {}

    for number, offset in offsets.items():
        _validate_object_number(number, size)
        if isinstance(offset, bool) or not isinstance(offset, int):
            raise ValueError(f"offset for object {number} must be an integer")
        if offset < 0 or offset > MAX_XREF_OFFSET:
            raise ValueError(f"offset for object {number} is outside the xref range")
    for number, generation in generations.items():
        _validate_object_number(number, size)
        if (
            isinstance(generation, bool)
            or not isinstance(generation, int)
            or not 0 <= generation <= 65535
        ):
            raise ValueError(f"generation for object {number} must be between 0 and 65535")

    free_numbers = [number for number in range(size) if number not in offsets]
    next_free = {
        number: free_numbers[index + 1] if index + 1 < len(free_numbers) else 0
        for index, number in enumerate(free_numbers)
    }

    lines = [b"xref", f"0 {size}".encode("ascii")]
    for number in range(size):
        if number in offsets:
            generation = generations.get(number, 0)
            lines.append(f"{offsets[number]:010d} {generation:05d} n ".encode("ascii"))
        else:
            lines.append(f"{next_free[number]:010d} 65535 f ".encode("ascii"))

    return b"\n".join(lines) + b"\n"


def find_startxref(data: bytes) -> int:
    """Return the byte offset stored after the final ``startxref`` keyword."""

    marker = b"startxref"
    index = data.rfind(marker)
    if index == -1:
        raise PdfParseError("startxref not found")
    parser = Parser(data, index + len(marker))
    try:
        offset = parser.read_integer()
    except PdfParseError as exc:
        raise PdfParseError("invalid startxref value", index) from exc
    if offset < 0 or offset >= len(data):
        raise PdfParseError("startxref points outside the file", index)
    return offset


def parse_xref(data: bytes, start_offset: int | None = None) -> XrefTable:
    """Parse a classic (not cross-reference-stream) xref table."""

    if start_offset is None:
        start_offset = find_startxref(data)
    if start_offset < 0 or start_offset >= len(data):
        raise PdfParseError("xref offset outside file", start_offset)

    if not data.startswith(b"xref", start_offset):
        raise PdfParseError("startxref does not point to an xref keyword", start_offset)
    end_of_keyword = start_offset + len(b"xref")
    if end_of_keyword < len(data) and data[end_of_keyword] not in b"\x00\t\n\x0c\r ":
        raise PdfParseError("startxref does not point to an xref keyword", start_offset)

    parser = Parser(data, start_offset)
    parser.expect_keyword(b"xref")

    entries: dict[int, XrefEntry] = {}
    while True:
        parser.skip_whitespace()
        if parser.startswith(b"trailer"):
            break
        if parser.at_end():
            raise PdfParseError("xref table has no trailer", parser.pos)

        subsection_start = parser.read_integer()
        count = parser.read_integer()
        if subsection_start < 0 or count < 0:
            raise PdfParseError("negative xref subsection", parser.pos)
        if count > 10_000_000:
            raise PdfParseError("unreasonably large xref subsection", parser.pos)

        for index in range(count):
            parser.skip_whitespace()
            offset = parser.read_integer()
            generation = parser.read_integer()
            parser.skip_whitespace()
            entry_type = parser.read_regular_token()
            if entry_type not in {b"n", b"f"}:
                raise PdfParseError("invalid xref entry type", parser.pos)
            try:
                entry = XrefEntry(
                    offset=offset,
                    generation=generation,
                    in_use=entry_type == b"n",
                )
            except ValueError as exc:
                raise PdfParseError(f"invalid xref entry: {exc}", parser.pos) from exc
            entries[subsection_start + index] = entry

    parser.expect_keyword(b"trailer")
    trailer = parser.parse_object()
    if not isinstance(trailer, PdfDictionary):
        raise PdfParseError("trailer is not a dictionary", parser.pos)

    return XrefTable(entries=entries, trailer=trailer, start_offset=start_offset)
