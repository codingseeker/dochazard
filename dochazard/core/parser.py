"""A small, dependency-free parser for the subset of PDF used by DocHazard.

The parser is used for validation and tests.  It is deliberately strict about
stream lengths and indirect object framing: those are the properties that the
generation engine must get right.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfBool,
    PdfDictionary,
    PdfName,
    PdfNull,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfStream,
    PdfString,
)

__all__ = ["Parser", "PdfParseError"]

_NUMBER_RE = re.compile(rb"[+-]?(?:\d+\.\d*|\.\d+|\d+)")
_INTEGER_RE = re.compile(rb"[+-]?\d+")
_HEX_DIGIT_RE = re.compile(rb"[0-9A-Fa-f]")
_HEX_PAIR_RE = re.compile(rb"[0-9A-Fa-f]{2}")
_WHITESPACE = frozenset(b"\x00\t\n\x0c\r ")
_DELIMITERS = frozenset(b"()<>[]{}/%")
_EOL = frozenset(b"\r\n")

Resolver = Callable[[PdfReference], PdfObject | None]


class PdfParseError(ValueError):
    """Raised when bytes cannot be parsed as the expected PDF structure."""

    def __init__(self, message: str, position: int | None = None) -> None:
        self.position = position
        suffix = f" at byte {position}" if position is not None else ""
        super().__init__(message + suffix)


class Parser:
    """Parse PDF objects from a byte buffer.

    ``resolve`` may be supplied to resolve indirect ``/Length`` values while
    parsing streams.  It is not used for arbitrary object parsing.
    """

    def __init__(self, data: bytes, pos: int = 0, resolve: Resolver | None = None) -> None:
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("data must be bytes")
        self.data = bytes(data)
        self.pos = pos
        self.resolve = resolve

    # -- low-level helpers -------------------------------------------------

    def at_end(self) -> bool:
        return self.pos >= len(self.data)

    def peek(self, size: int = 1) -> bytes:
        return self.data[self.pos : self.pos + size]

    def startswith(self, token: bytes) -> bool:
        return self.data.startswith(token, self.pos)

    def advance(self, size: int = 1) -> None:
        self.pos += size

    def skip_whitespace(self) -> None:
        """Skip PDF whitespace and comments."""

        while self.pos < len(self.data):
            byte = self.data[self.pos]
            if byte in _WHITESPACE:
                self.pos += 1
                continue
            if byte == ord("%"):
                newline = self.data.find(b"\n", self.pos)
                if newline == -1:
                    self.pos = len(self.data)
                else:
                    self.pos = newline + 1
                continue
            break

    def read_regular_token(self) -> bytes:
        """Read a token that ends at whitespace or a delimiter."""

        start = self.pos
        while self.pos < len(self.data):
            byte = self.data[self.pos]
            if byte in _WHITESPACE or byte in _DELIMITERS:
                break
            self.pos += 1
        if self.pos == start:
            raise PdfParseError("expected a token", self.pos)
        return self.data[start : self.pos]

    def read_integer(self) -> int:
        self.skip_whitespace()
        match = _INTEGER_RE.match(self.data, self.pos)
        if match is None:
            raise PdfParseError("expected an integer", self.pos)
        self.pos = match.end()
        return int(match.group())

    def expect_keyword(self, keyword: bytes) -> None:
        self.skip_whitespace()
        if not self.startswith(keyword):
            raise PdfParseError(f"expected {keyword!r}", self.pos)
        end = self.pos + len(keyword)
        if end < len(self.data):
            following = self.data[end]
            if following not in _WHITESPACE and following not in _DELIMITERS:
                raise PdfParseError(f"expected {keyword!r}", self.pos)
        self.pos = end

    # -- object parsing ----------------------------------------------------

    def parse_object(self) -> PdfObject:
        self.skip_whitespace()
        if self.at_end():
            raise PdfParseError("unexpected end of data", self.pos)

        if self.startswith(b"<<"):
            return self.parse_dictionary()
        if self.startswith(b"["):
            return self.parse_array()
        if self.startswith(b"<"):
            return self.parse_hex_string()
        if self.startswith(b"("):
            return self.parse_literal_string()
        if self.startswith(b"/"):
            return PdfName(self.parse_name_bytes())
        if self.startswith(b"true"):
            self._expect_literal_keyword(b"true")
            return PdfBool(True)
        if self.startswith(b"false"):
            self._expect_literal_keyword(b"false")
            return PdfBool(False)
        if self.startswith(b"null"):
            self._expect_literal_keyword(b"null")
            return PdfNull()

        match = _NUMBER_RE.match(self.data, self.pos)
        if match is not None:
            return self._parse_number_or_reference(match)

        raise PdfParseError("unrecognised PDF object", self.pos)

    def _expect_literal_keyword(self, keyword: bytes) -> None:
        if not self.startswith(keyword):
            raise PdfParseError(f"expected {keyword!r}", self.pos)
        end = self.pos + len(keyword)
        if end < len(self.data):
            following = self.data[end]
            if following not in _WHITESPACE and following not in _DELIMITERS:
                raise PdfParseError(f"invalid keyword at {keyword!r}", self.pos)
        self.pos = end

    def _parse_number_or_reference(self, match: re.Match[bytes]) -> PdfNumber | PdfReference:
        text = match.group()
        self.pos = match.end()
        after_first = self.pos

        if b"." not in text:
            self.skip_whitespace()
            second = _INTEGER_RE.match(self.data, self.pos)
            if second is not None:
                self.pos = second.end()
                self.skip_whitespace()
                if self.startswith(b"R"):
                    end = self.pos + 1
                    if end >= len(self.data) or (
                        self.data[end] in _WHITESPACE or self.data[end] in _DELIMITERS
                    ):
                        self.pos = end
                        object_number = int(text)
                        generation = int(second.group())
                        try:
                            return PdfReference(object_number, generation)
                        except (TypeError, ValueError) as exc:
                            raise PdfParseError(str(exc), after_first) from exc

            self.pos = after_first
            return PdfNumber(int(text))

        return PdfNumber(float(text))

    def parse_name_bytes(self) -> bytes:
        self.skip_whitespace()
        if not self.startswith(b"/"):
            raise PdfParseError("expected a name", self.pos)
        self.pos += 1
        raw = bytearray()
        while self.pos < len(self.data):
            byte = self.data[self.pos]
            if byte in _WHITESPACE or byte in _DELIMITERS:
                break
            raw.append(byte)
            self.pos += 1

        decoded = bytearray()
        index = 0
        while index < len(raw):
            if raw[index] == ord("#") and index + 2 < len(raw):
                pair = bytes(raw[index + 1 : index + 3])
                if _HEX_PAIR_RE.fullmatch(pair):
                    decoded.append(int(pair, 16))
                    index += 3
                    continue
            decoded.append(raw[index])
            index += 1
        return bytes(decoded)

    def parse_literal_string(self) -> PdfString:
        self.skip_whitespace()
        if not self.startswith(b"("):
            raise PdfParseError("expected a literal string", self.pos)
        self.pos += 1
        depth = 1
        result = bytearray()

        while self.pos < len(self.data):
            byte = self.data[self.pos]
            self.pos += 1

            if byte == ord("\\"):
                if self.at_end():
                    raise PdfParseError("unterminated escape in string", self.pos - 1)
                escaped = self.data[self.pos]
                self.pos += 1
                mapping = {
                    ord("n"): 0x0A,
                    ord("r"): 0x0D,
                    ord("t"): 0x09,
                    ord("b"): 0x08,
                    ord("f"): 0x0C,
                    ord("("): 0x28,
                    ord(")"): 0x29,
                    ord("\\"): 0x5C,
                }
                if escaped in mapping:
                    result.append(mapping[escaped])
                elif escaped in _EOL:
                    if escaped == 0x0D and self.peek() == b"\n":
                        self.pos += 1
                elif ord("0") <= escaped <= ord("7"):
                    octal = bytearray([escaped])
                    while len(octal) < 3 and self.pos < len(self.data):
                        candidate = self.data[self.pos]
                        if not ord("0") <= candidate <= ord("7"):
                            break
                        octal.append(candidate)
                        self.pos += 1
                    result.append(int(octal, 8) & 0xFF)
                else:
                    result.append(escaped)
                continue

            if byte == ord("("):
                depth += 1
                result.append(byte)
                continue
            if byte == ord(")"):
                depth -= 1
                if depth == 0:
                    return PdfString(bytes(result))
                result.append(byte)
                continue
            result.append(byte)

        raise PdfParseError("unterminated literal string", self.pos)

    def parse_hex_string(self) -> PdfString:
        self.skip_whitespace()
        if not self.startswith(b"<") or self.startswith(b"<<"):
            raise PdfParseError("expected a hexadecimal string", self.pos)
        self.pos += 1
        digits = bytearray()
        while self.pos < len(self.data):
            byte = self.data[self.pos]
            self.pos += 1
            if byte == ord(">"):
                if len(digits) % 2:
                    digits.append(ord("0"))
                try:
                    return PdfString.hex(bytes.fromhex(digits.decode("ascii")))
                except ValueError as exc:
                    raise PdfParseError("invalid hexadecimal string", self.pos) from exc
            if byte in _WHITESPACE:
                continue
            if not _HEX_DIGIT_RE.fullmatch(bytes([byte])):
                raise PdfParseError("invalid character in hexadecimal string", self.pos - 1)
            digits.append(byte)
        raise PdfParseError("unterminated hexadecimal string", self.pos)

    def parse_array(self) -> PdfArray:
        self.skip_whitespace()
        if not self.startswith(b"["):
            raise PdfParseError("expected an array", self.pos)
        self.pos += 1
        items: list[PdfObject] = []
        while True:
            self.skip_whitespace()
            if self.at_end():
                raise PdfParseError("unterminated array", self.pos)
            if self.startswith(b"]"):
                self.pos += 1
                return PdfArray(items)
            items.append(self.parse_object())

    def parse_dictionary(self) -> PdfDictionary:
        self.skip_whitespace()
        if not self.startswith(b"<<"):
            raise PdfParseError("expected a dictionary", self.pos)
        self.pos += 2
        entries: dict[bytes, PdfObject] = {}
        while True:
            self.skip_whitespace()
            if self.at_end():
                raise PdfParseError("unterminated dictionary", self.pos)
            if self.startswith(b">>"):
                self.pos += 2
                return PdfDictionary(entries)
            key = self.parse_name_bytes()
            entries[key] = self.parse_object()

    # -- indirect objects --------------------------------------------------

    def parse_indirect_object(self, offset: int | None = None) -> IndirectObject:
        if offset is not None:
            if offset < 0 or offset >= len(self.data):
                raise PdfParseError("object offset outside file", offset)
            self.pos = offset

        # An xref offset must point at the object header, not at preceding
        # whitespace or comments.  Being strict here catches corrupt xrefs that
        # would otherwise be "repaired" by comment skipping.
        if self.pos >= len(self.data):
            raise PdfParseError("unexpected end of data", self.pos)
        if self.data[self.pos] not in b"+-0123456789":
            raise PdfParseError("object does not start with an object header", self.pos)

        object_number = self.read_integer()
        generation = self.read_integer()
        self.expect_keyword(b"obj")

        value = self.parse_object()
        self.skip_whitespace()
        if isinstance(value, PdfDictionary) and self.startswith(b"stream"):
            value = self._parse_stream(value)
            self.skip_whitespace()

        self.expect_keyword(b"endobj")
        return IndirectObject(object_number, generation, value)

    def _parse_stream(self, dictionary: PdfDictionary) -> PdfStream:
        self.expect_keyword(b"stream")
        if self.startswith(b"\r\n"):
            self.pos += 2
        elif self.peek() in (b"\r", b"\n"):
            self.pos += 1
        else:
            raise PdfParseError("stream keyword must be followed by an EOL", self.pos)

        length_value = dictionary.get("Length")
        if isinstance(length_value, PdfReference):
            if self.resolve is None:
                raise PdfParseError("cannot resolve indirect stream length", self.pos)
            length_value = self.resolve(length_value)
        if not isinstance(length_value, PdfNumber) or not length_value.is_integer:
            raise PdfParseError("stream length must be a direct integer", self.pos)
        length = int(length_value.value)
        if length < 0:
            raise PdfParseError("stream length cannot be negative", self.pos)
        if self.pos + length > len(self.data):
            raise PdfParseError("stream data extends beyond end of file", self.pos)

        payload = self.data[self.pos : self.pos + length]
        self.pos += length

        if self.startswith(b"\r\n"):
            self.pos += 2
        elif self.peek() in (b"\r", b"\n"):
            self.pos += 1
        else:
            raise PdfParseError("stream data is not followed by an EOL", self.pos)

        # Some producers put spaces or tabs before ``endstream``.  They are not
        # part of the stream data and do not affect /Length.
        while self.peek() in (b" ", b"\t"):
            self.pos += 1

        if not self.startswith(b"endstream"):
            raise PdfParseError("expected endstream", self.pos)
        self.pos += len(b"endstream")
        return PdfStream(dictionary, payload)
