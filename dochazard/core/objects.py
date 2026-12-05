"""In-memory representation of PDF objects.

The object model intentionally stores PDF-level values rather than Python
values.  That keeps serialization decisions (string escaping, name encoding,
number formatting, stream lengths) explicit and testable.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


class PdfObject:
    """Base class for every PDF value."""


@dataclass(frozen=True, slots=True)
class PdfNull(PdfObject):
    """The PDF ``null`` object."""


@dataclass(frozen=True, slots=True)
class PdfBool(PdfObject):
    """A PDF boolean."""

    value: bool

    def __post_init__(self) -> None:
        if not isinstance(self.value, bool):
            raise TypeError("PdfBool value must be bool")


@dataclass(frozen=True, slots=True)
class PdfNumber(PdfObject):
    """A PDF integer or real number.

    ``bool`` is rejected even though it is a subclass of ``int``.
    """

    value: int | float

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)):
            raise TypeError("PdfNumber value must be int or float")

    @property
    def is_integer(self) -> bool:
        return isinstance(self.value, int)


@dataclass(frozen=True, slots=True)
class PdfString(PdfObject):
    """A PDF string, stored as decoded bytes.

    ``hexadecimal`` records the preferred serialized form; it does not change
    the meaning of ``data``.
    """

    data: bytes
    hexadecimal: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.data, (bytes, bytearray)):
            raise TypeError("PdfString data must be bytes")
        object.__setattr__(self, "data", bytes(self.data))

    @classmethod
    def from_text(cls, value: str, *, encoding: str = "utf-8") -> PdfString:
        return cls(value.encode(encoding))

    @classmethod
    def hex(cls, data: bytes) -> PdfString:
        return cls(data, hexadecimal=True)

    def as_text(self, *, encoding: str = "utf-8") -> str:
        return self.data.decode(encoding)


@dataclass(frozen=True, slots=True)
class PdfName(PdfObject):
    """A PDF name, stored without the leading slash and with escapes decoded."""

    value: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.value, (bytes, bytearray)):
            raise TypeError("PdfName value must be bytes")
        object.__setattr__(self, "value", bytes(self.value))

    @classmethod
    def from_text(cls, value: str, *, encoding: str = "utf-8") -> PdfName:
        return cls(value.encode(encoding))

    def as_text(self, *, encoding: str = "utf-8") -> str:
        return self.value.decode(encoding)


@dataclass(slots=True)
class PdfArray(PdfObject):
    """A PDF array."""

    items: list[PdfObject] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.items = [to_pdf(item) for item in self.items]

    def __iter__(self) -> Iterator[PdfObject]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def append(self, value: Any) -> None:
        self.items.append(to_pdf(value))


@dataclass(slots=True)
class PdfDictionary(PdfObject):
    """A PDF dictionary.

    Keys are normalised to bytes (without a leading slash).  Insertion order is
    preserved so that deterministic construction produces deterministic bytes.
    """

    entries: dict[bytes, PdfObject] = field(default_factory=dict)

    def __post_init__(self) -> None:
        normalised: dict[bytes, PdfObject] = {}
        for key, value in self.entries.items():
            normalised[_normalise_key(key)] = to_pdf(value)
        self.entries = normalised

    def __getitem__(self, key: str | bytes) -> PdfObject:
        return self.entries[_normalise_key(key)]

    def __setitem__(self, key: str | bytes, value: Any) -> None:
        self.entries[_normalise_key(key)] = to_pdf(value)

    def __contains__(self, key: object) -> bool:
        if isinstance(key, (str, bytes)):
            return _normalise_key(key) in self.entries
        return False

    def __iter__(self) -> Iterator[bytes]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def get(self, key: str | bytes, default: PdfObject | None = None) -> PdfObject | None:
        return self.entries.get(_normalise_key(key), default)

    def set(self, key: str | bytes, value: Any) -> PdfDictionary:
        self[key] = value
        return self

    def items(self) -> Iterable[tuple[bytes, PdfObject]]:
        return self.entries.items()

    def copy(self) -> PdfDictionary:
        return PdfDictionary(dict(self.entries))


@dataclass(slots=True)
class PdfStream(PdfObject):
    """A PDF stream object.

    ``Length`` is always kept in sync with the actual payload.  Filters are not
    applied by the object model; a transformation stage may replace ``data``
    and add the corresponding filter entry later.
    """

    dictionary: PdfDictionary
    data: bytes

    def __post_init__(self) -> None:
        if isinstance(self.dictionary, Mapping):
            self.dictionary = PdfDictionary(dict(self.dictionary))
        if not isinstance(self.dictionary, PdfDictionary):
            raise TypeError("PdfStream dictionary must be a PdfDictionary")
        if not isinstance(self.data, (bytes, bytearray)):
            raise TypeError("PdfStream data must be bytes")
        self.data = bytes(self.data)
        self.dictionary[b"Length"] = PdfNumber(len(self.data))

    @classmethod
    def of(cls, data: bytes, **entries: Any) -> PdfStream:
        dictionary = PdfDictionary()
        for key, value in entries.items():
            dictionary[key] = value
        return cls(dictionary, bytes(data))


@dataclass(frozen=True, slots=True)
class PdfReference(PdfObject):
    """An indirect object reference such as ``12 0 R``."""

    object_number: int
    generation: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.object_number, bool) or not isinstance(self.object_number, int):
            raise TypeError("object_number must be an int")
        if isinstance(self.generation, bool) or not isinstance(self.generation, int):
            raise TypeError("generation must be an int")
        if self.object_number < 1:
            raise ValueError("object_number must be >= 1")
        if not 0 <= self.generation <= 65535:
            raise ValueError("generation must be between 0 and 65535")


@dataclass(frozen=True, slots=True)
class IndirectObject:
    """An indirect object together with its object number and generation."""

    object_number: int
    generation: int
    value: PdfObject

    def __post_init__(self) -> None:
        if isinstance(self.object_number, bool) or not isinstance(self.object_number, int):
            raise TypeError("object_number must be an int")
        if isinstance(self.generation, bool) or not isinstance(self.generation, int):
            raise TypeError("generation must be an int")
        if self.object_number < 1:
            raise ValueError("object_number must be >= 1")
        if not 0 <= self.generation <= 65535:
            raise ValueError("generation must be between 0 and 65535")
        if not isinstance(self.value, PdfObject):
            object.__setattr__(self, "value", to_pdf(self.value))

    @property
    def reference(self) -> PdfReference:
        return PdfReference(self.object_number, self.generation)


PdfValue = PdfObject


def _normalise_key(key: str | bytes) -> bytes:
    if isinstance(key, str):
        return key.encode("utf-8")
    if isinstance(key, bytes):
        return key
    raise TypeError("dictionary keys must be str or bytes")


def to_pdf(value: Any) -> PdfObject:
    """Convert a convenient Python value to a PDF object.

    Existing :class:`PdfObject` instances are returned unchanged.  Strings and
    bytes become PDF strings; mapping keys become PDF names.
    """

    if isinstance(value, PdfObject):
        return value
    if value is None:
        return PdfNull()
    if isinstance(value, bool):
        return PdfBool(value)
    if isinstance(value, (int, float)):
        return PdfNumber(value)
    if isinstance(value, str):
        return PdfString(value.encode("utf-8"))
    if isinstance(value, (bytes, bytearray)):
        return PdfString(bytes(value))
    if isinstance(value, Mapping):
        entries: dict[bytes, PdfObject] = {}
        for key, item in value.items():
            if not isinstance(key, (str, bytes)):
                raise TypeError("dictionary keys must be str or bytes")
            entries[_normalise_key(key)] = to_pdf(item)
        return PdfDictionary(entries)
    if isinstance(value, Sequence):
        return PdfArray([to_pdf(item) for item in value])
    raise TypeError(f"cannot convert {type(value).__name__} to a PDF object")
