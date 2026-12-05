from __future__ import annotations

import shutil
import subprocess
import time
from collections.abc import Callable

from dochazard.processors.base import (
    ProcessorError,
    ProcessorOperation,
    ProcessorResult,
    ProcessorSpec,
)

__all__ = [
    "ALL_FORMATS",
    "ExifToolAdapter",
    "FileAdapter",
    "GzipAdapter",
    "IdentifyAdapter",
    "MutoolAdapter",
    "PdfInfoAdapter",
    "PdftotextAdapter",
    "ProcessorAdapter",
    "QpdfAdapter",
    "TarAdapter",
    "UnzipAdapter",
]

ALL_FORMATS: tuple[str, ...] = (
    "pdf",
    "png",
    "jpeg",
    "gif",
    "webp",
    "tiff",
    "bmp",
    "txt",
    "markdown",
    "html",
    "xml",
    "svg",
    "rtf",
    "docx",
    "pptx",
    "xlsx",
    "odt",
    "ods",
    "odp",
    "epub",
    "gzip",
    "tar",
)
_IMAGE_FORMATS = ("png", "jpeg", "gif", "webp", "tiff", "bmp")
_OFFICE_FORMATS = ("docx", "pptx", "xlsx", "odt", "ods", "odp", "epub")

CommandBuilder = Callable[[str, str, str | None], list[str]]


def _default_command(name: str, path: str, operation: str) -> list[str]:
    if name == "qpdf" and operation == "check":
        return ["qpdf", "--check", path]
    if name == "pdfinfo" and operation == "info":
        return ["pdfinfo", path]
    if name == "pdftotext" and operation == "text":
        return ["pdftotext", path, "-"]
    if name == "mutool" and operation == "show":
        return ["mutool", "show", "pdf", path]
    if name == "exiftool" and operation == "metadata":
        return ["exiftool", "-S", path]
    if name == "identify" and operation == "metadata":
        return ["identify", "-verbose", path]
    if name == "identify" and operation == "info":
        return ["identify", path]
    if name == "unzip" and operation == "list":
        return ["unzip", "-l", path]
    if name == "tar" and operation == "list":
        return ["tar", "-tf", path]
    if name == "gzip" and operation == "info":
        return ["gzip", "-l", path]
    if name == "file" and operation == "detect":
        return ["file", "--brief", path]
    raise ProcessorError(f"unsupported operation {operation} for {name}")


class ProcessorAdapter:
    spec: ProcessorSpec

    def __init__(
        self,
        *,
        name: str,
        executable: str,
        supported_operations: tuple[str, ...],
        timeout_seconds: float = 30.0,
        max_output_bytes: int = 1024 * 1024,
        display_name: str = "",
        supported_formats: tuple[str, ...] = ("pdf",),
        version_arguments: tuple[str, ...] = ("--version",),
        operations: tuple[ProcessorOperation, ...] = (),
        command_builder: CommandBuilder | None = None,
    ) -> None:
        self.spec = ProcessorSpec(
            name=name,
            executable=executable,
            supported_operations=supported_operations,
            timeout_seconds=timeout_seconds,
            max_output_bytes=max_output_bytes,
            display_name=display_name,
            supported_formats=supported_formats,
            version_arguments=version_arguments,
            operations=operations,
        )
        self._command_builder = command_builder
        self._version_cache: str | None = None
        self._version_checked = False

    def check(self) -> bool:
        return shutil.which(self.spec.executable) is not None

    def supports(self, format_id: str) -> bool:
        return self.spec.supports_format(format_id)

    def operations_for(self, format_id: str | None = None) -> tuple[ProcessorOperation, ...]:
        return self.spec.operations_for(format_id)

    def version(self) -> str | None:
        if self._version_checked:
            return self._version_cache
        self._version_checked = True
        if not self.check():
            return None
        try:
            completed = subprocess.run(
                [self.spec.executable, *self.spec.version_arguments],
                shell=False,
                capture_output=True,
                timeout=min(self.spec.timeout_seconds, 5.0),
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        output = completed.stdout or completed.stderr
        for raw_line in output.decode("utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if line:
                self._version_cache = line[:200]
                break
        return self._version_cache

    def _command(self, path: str, operation: str, format_id: str | None) -> list[str]:
        if operation not in self.spec.supported_operations:
            raise ProcessorError(f"unsupported operation {operation} for {self.spec.name}")
        if format_id is not None and not self.supports(format_id):
            raise ProcessorError(f"{self.spec.name} does not support format {format_id}")
        if self._command_builder is not None:
            return self._command_builder(self.spec.name, path, operation)
        return _default_command(self.spec.name, path, operation)

    def _execute(
        self, path: str, operation: str, format_id: str | None
    ) -> tuple[int, str, str, bool, float]:
        command = self._command(path, operation, format_id)
        started = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                shell=False,
                capture_output=True,
                timeout=self.spec.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return 124, "", "timeout", True, time.monotonic() - started
        except OSError as exc:
            return 127, "", str(exc), False, time.monotonic() - started
        return (
            int(completed.returncode),
            completed.stdout.decode("utf-8", errors="replace"),
            completed.stderr.decode("utf-8", errors="replace"),
            False,
            time.monotonic() - started,
        )

    def run(self, path: str, operation: str, *, format_id: str | None = None) -> ProcessorResult:
        available = self.check()
        returncode, stdout, stderr, timed_out, duration = self._execute(path, operation, format_id)
        return ProcessorResult(
            name=self.spec.name,
            operation=operation,
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
            timed_out=timed_out,
            output_exceeded=len(stdout.encode("utf-8")) + len(stderr.encode("utf-8"))
            > self.spec.max_output_bytes,
            available=available,
            format_id=format_id,
            version=self.version(),
            duration_seconds=duration,
        )


class QpdfAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="qpdf",
            executable="qpdf",
            supported_operations=("check",),
            supported_formats=("pdf",),
            operations=(ProcessorOperation("check", "pdf", "structural check"),),
            version_arguments=("--version",),
        )


class PdfInfoAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="pdfinfo",
            executable="pdfinfo",
            supported_operations=("info",),
            supported_formats=("pdf",),
            operations=(ProcessorOperation("info", "pdf", "metadata extraction"),),
            version_arguments=("-v",),
        )


class PdftotextAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="pdftotext",
            executable="pdftotext",
            supported_operations=("text",),
            supported_formats=("pdf",),
            operations=(ProcessorOperation("text", "pdf", "text extraction"),),
            version_arguments=("-v",),
        )


class MutoolAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="mutool",
            executable="mutool",
            supported_operations=("show",),
            supported_formats=("pdf",),
            operations=(ProcessorOperation("show", "pdf", "object display"),),
            version_arguments=("-v",),
        )


class ExifToolAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="exiftool",
            executable="exiftool",
            supported_operations=("metadata",),
            display_name="ExifTool",
            supported_formats=_IMAGE_FORMATS,
            operations=tuple(
                ProcessorOperation("metadata", format_id, "metadata extraction")
                for format_id in _IMAGE_FORMATS
            ),
            version_arguments=("-ver",),
        )


class IdentifyAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="identify",
            executable="identify",
            supported_operations=("info", "metadata"),
            display_name="ImageMagick identify",
            supported_formats=_IMAGE_FORMATS,
            operations=tuple(
                ProcessorOperation(operation, format_id, "image inspection")
                for format_id in _IMAGE_FORMATS
                for operation in ("info", "metadata")
            ),
            version_arguments=("--version",),
        )


class UnzipAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="unzip",
            executable="unzip",
            supported_operations=("list",),
            display_name="Info-ZIP unzip",
            supported_formats=_OFFICE_FORMATS,
            operations=tuple(
                ProcessorOperation("list", format_id, "container listing")
                for format_id in _OFFICE_FORMATS
            ),
            version_arguments=("-v",),
        )


class TarAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="tar",
            executable="tar",
            supported_operations=("list",),
            display_name="GNU tar",
            supported_formats=("tar",),
            operations=(ProcessorOperation("list", "tar", "archive listing"),),
            version_arguments=("--version",),
        )


class GzipAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="gzip",
            executable="gzip",
            supported_operations=("info",),
            display_name="GNU gzip",
            supported_formats=("gzip",),
            operations=(ProcessorOperation("info", "gzip", "compressed stream listing"),),
            version_arguments=("--version",),
        )


class FileAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="file",
            executable="file",
            supported_operations=("detect",),
            display_name="file",
            supported_formats=ALL_FORMATS,
            operations=tuple(
                ProcessorOperation("detect", format_id, "type detection")
                for format_id in ALL_FORMATS
            ),
            version_arguments=("--version",),
        )
