from __future__ import annotations

import shutil
import subprocess

from dochazard.processors.base import ProcessorError, ProcessorResult, ProcessorSpec

__all__ = [
    "MutoolAdapter",
    "PdfInfoAdapter",
    "PdftotextAdapter",
    "ProcessorAdapter",
    "QpdfAdapter",
]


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
    ) -> None:
        self.spec = ProcessorSpec(
            name=name,
            executable=executable,
            supported_operations=supported_operations,
            timeout_seconds=timeout_seconds,
            max_output_bytes=max_output_bytes,
        )

    def check(self) -> bool:
        return shutil.which(self.spec.executable) is not None

    def _execute(self, path: str, operation: str) -> tuple[int, str, str, bool]:
        command: list[str] = [self.spec.executable]
        if self.spec.name == "qpdf":
            command.extend(["--check", path])
        elif self.spec.name == "pdfinfo":
            command.append(path)
        elif self.spec.name == "pdftotext":
            command.extend([path, "-"])
        elif self.spec.name == "mutool":
            command.extend(["show", "pdf", path])
        else:
            raise ProcessorError(f"unsupported processor: {self.spec.name}")
        if operation not in self.spec.supported_operations:
            raise ProcessorError(f"unsupported operation {operation} for {self.spec.name}")
        try:
            completed = subprocess.run(
                command,
                shell=False,
                capture_output=True,
                timeout=self.spec.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return 124, "", "timeout", True
        return (
            int(completed.returncode),
            completed.stdout.decode("utf-8", errors="replace"),
            completed.stderr.decode("utf-8", errors="replace"),
            False,
        )

    def run(self, path: str, operation: str) -> ProcessorResult:
        available = self.check()
        returncode, stdout, stderr, timed_out = self._execute(path, operation)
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
        )


class QpdfAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="qpdf",
            executable="qpdf",
            supported_operations=("check",),
            timeout_seconds=30.0,
            max_output_bytes=1024 * 1024,
        )


class PdfInfoAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="pdfinfo",
            executable="pdfinfo",
            supported_operations=("info",),
            timeout_seconds=30.0,
            max_output_bytes=1024 * 1024,
        )


class PdftotextAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="pdftotext",
            executable="pdftotext",
            supported_operations=("text",),
            timeout_seconds=30.0,
            max_output_bytes=1024 * 1024,
        )


class MutoolAdapter(ProcessorAdapter):
    def __init__(self) -> None:
        super().__init__(
            name="mutool",
            executable="mutool",
            supported_operations=("show",),
            timeout_seconds=30.0,
            max_output_bytes=1024 * 1024,
        )
