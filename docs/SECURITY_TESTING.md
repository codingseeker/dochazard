# Security Testing

This document covers the security-testing layer introduced after the
multi-format inspection foundation. It describes deterministic fixtures,
controlled malformed artifacts, format-specific transformations, format test
manifests, detection checks, structural-versus-security separation and resource
limits.

## 1. Scope and boundaries

The security-testing layer is local and passive:

- Fixtures are generated in memory from deterministic seeds.
- Inspection parses bytes without opening, rendering or executing documents.
- No fixture generation, mutation or transformation performs network access.
- Subprocess execution belongs to the processor layer and is opt-in.
- External references are inert strings. Nothing resolves a URL or file path.
- Resource limits are applied before or during parsing.

The layer does not claim that a generated artifact is safe, vulnerable or
exploitable. It records structural facts and security-relevant observations.

## 2. Safe fixtures

`dochazard.testing.fixtures` provides one deterministic baseline fixture for
every registered format adapter:

```python
from dochazard.testing import fixture_for, fixture_ids

payload = fixture_for("png", seed=42)
assert fixture_for("png", seed=42) == payload
```

Supported fixture IDs:

`pdf`, `png`, `jpeg`, `gif`, `webp`, `tiff`, `bmp`, `txt`, `markdown`,
`html`, `xml`, `svg`, `rtf`, `docx`, `pptx`, `xlsx`, `odt`, `ods`, `odp`,
`epub`, `gzip`, `tar`.

Fixtures use only the Python standard library. They are deliberately small and
are not intended to be visually complete documents.

## 3. Controlled malformed generation

`dochazard.testing.mutations` applies deterministic mutations to a fixture:

```python
from dochazard.testing import fixture_for, mutate

source = fixture_for("docx")
malformed = mutate(source, "zip-slip", format_id="docx", seed=1)
```

Available mutation classes:

| Mutation | Purpose |
|---|---|
| `truncate` | Remove trailing bytes. |
| `flip-byte` | Flip one deterministic byte in the body. |
| `append-trailing` | Append inert trailing data. |
| `html-script` | Insert inline script content into HTML. |
| `svg-script` | Insert inline script content into SVG. |
| `xml-entity` | Add an external entity declaration to XML. |
| `markdown-script` | Append an active Markdown link. |
| `zip-slip` | Add a traversal path to a ZIP-based container. |
| `zip-duplicate` | Add duplicate ZIP member names. |
| `zip-macro` | Add macro-like parts to an office container. |
| `gzip-corrupt-crc` | Corrupt the GZIP payload CRC. |
| `gzip-trailing` | Append bytes after a GZIP member. |
| `tar-traversal` | Create a TAR with a traversal member. |
| `tar-add-file` | Append a regular TAR member. |
| `rtf-active` | Insert an embedded object and active field. |
| `png-pdf-polyglot` | Append a PDF header to a PNG. |
| `zip-add-entry` | Append a regular ZIP member. |

Each mutation declares the formats it supports. Unsupported combinations raise
an error rather than silently producing an unrelated artifact.

## 4. Format-specific transformations

`dochazard.testing.transforms` provides controlled byte-level changes that
preserve the outer format:

```python
from dochazard.testing import apply_format_transform, fixture_for

source = fixture_for("webp")
changed = apply_format_transform(source, "webp-junk-chunk", format_id="webp")
```

Implemented transforms include:

- PNG text chunk insertion.
- JPEG comment segments.
- GIF comment extensions.
- WebP unknown chunks.
- HTML external links.
- SVG external image references.
- XML comments.
- Markdown links.
- RTF embedded objects.
- Plain-text lines.
- PDF trailing comments.
- ZIP marker members.
- GZIP trailing data.
- TAR members.

Transforms are deterministic, record expected findings where applicable and
retain format detection for the baseline fixture.

## 5. Format test manifests

`dochazard.testing.manifests` defines format-specific test manifests with stable
IDs such as `FMT-PNG-002` and `FMT-DOCX-003`.

A manifest declares:

- Format, category and description.
- Generator and optional mutation.
- Expected detection, structural validity and finding codes.
- Expected security risk where meaningful.
- Safety classification and tags.

Evaluation produces named checks and a full validation result:

```python
from dochazard.testing import get_format_test_registry

test = get_format_test_registry().get("FMT-HTML-002")
outcome = test.evaluate()
assert outcome.passed
```

Selection modes mirror the PDF module registry:

```python
from dochazard.testing import select_format_tests

tests = select_format_tests(format_ids=["png", "docx"])
tests = select_format_tests(category="malformed")
tests = select_format_tests(all_tests=True)
```

## 6. Structural validity and security behaviour

`dochazard.formats.validation.validate_bytes` returns a result split into two
independent parts:

```python
from dochazard.formats import validate_bytes

result = validate_bytes(payload)
assert result.structural.valid
assert result.security.risk_level in {"none", "low", "medium", "high"}
```

`StructuralValidation` contains detection state, truncation state, malformed
state and error/warning findings. `SecurityAssessment` contains active content,
external references, embedded content, suspicious embedded items, polyglot
indicators, observations and a risk level.

A structurally valid file can still contain active content. A malformed file
can have no security-relevant content. The two fields intentionally never
collapse into a single verdict.

## 7. Detection checks

Format inspection is content-signature driven. Extension and MIME values are
secondary comparison signals:

```python
from dochazard.formats import get_registry

comparison = get_registry().compare_signals(
    payload, extension=".jpg", declared_mime="image/jpeg"
)
assert not comparison.consistent
```

Signals include:

- Extension-to-format mapping.
- MIME-to-format mapping.
- Magic-byte signatures.
- Extension-versus-content mismatch.
- MIME-versus-content mismatch.
- Extension-versus-MIME disagreement.
- Unknown extension or MIME values.

Polyglot indicators are computed separately by `scan_polyglots`, which records
the detected signatures, offsets and embedded formats.

## 8. Embedded-content inventory

`build_inventory` converts container entries and security findings into a
normalised inventory. Items are classified as media, archive, macro, script,
executable, active object, attachment, external reference or OLE object.

```python
from dochazard.formats import build_inventory

inventory = build_inventory(report)
for item in inventory.suspicious:
    print(item.name, item.kind, item.flags)
```

The inventory is evidence-based: it uses observed entries, flags and findings,
not filename claims alone.

## 9. Resource controls

`InspectionLimits` controls:

| Limit | Purpose |
|---|---|
| `max_bytes` | Maximum input size. |
| `max_entries` | Maximum container entries or parser blocks. |
| `max_depth` | Maximum XML or RTF nesting depth. |
| `max_uncompressed_bytes` | Maximum decompressed output. |
| `max_text_bytes` | Maximum decoded or inspected text. |
| `max_nesting` | Maximum archive nesting depth. |
| `max_seconds` | Inspection wall-clock budget. |

`InspectionBudget` provides an explicit clock-based deadline. `FormatRegistry`
also accepts an injectable clock for deterministic timeout tests.

Container inspection uses in-memory ZIP reads with bounded member access. It
does not extract archives to disk. GZIP decompression stops at the declared
limit. TAR and ZIP entry counts are bounded. XML and RTF parsers enforce depth
limits, and the XML parser blocks external entity resolution.

## 10. Usage example

```python
from dochazard.formats import validate_bytes
from dochazard.testing import fixture_for, mutate

payload = mutate(
    fixture_for("xlsx"),
    "zip-slip",
    format_id="xlsx",
)

result = validate_bytes(payload, format_id="xlsx")
print(result.structural.valid)
print(result.structural.truncated)
print(result.security.risk_level)
print(result.security.inventory.to_dict())
print([finding.code for finding in result.report.findings])
```

## 11. Limitations

- Fixtures are minimal and do not cover every variant of each format.
- Mutations are controlled, not comprehensive fuzzing.
- Structural validity is parser-specific and does not guarantee how a
  third-party reader will behave.
- Media decoding, rendering and remote resource retrieval are out of scope.
- A polyglot indicator is a signature observation, not proof of exploitability.
