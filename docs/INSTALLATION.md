# Installation

## Requirements

- Python 3.12 or newer (tested with CPython 3.14 on Fedora Linux).
- `pip` and `venv` from the Python distribution.
- No mandatory system service, database, container or cloud account.

Optional external tools are detected by `dochazard doctor` but are not
required in 0.3:

- `qpdf`
- `pdfinfo` (Poppler)
- `pdftotext` (Poppler)
- `mutool` (MuPDF)

## Recommended installation

```bash
git clone https://github.com/DocHazard/DocHazard.git
cd DocHazard
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
```

Verify:

```bash
dochazard --version
dochazard --help
dochazard doctor
```

Expected version output:

```text
dochazard 0.3.0
```

## Development installation

```bash
pip install -e '.[dev]'
```

This installs pytest, Hypothesis, Ruff and mypy in addition to runtime
dependencies.

## Running without activating the environment

```bash
.venv/bin/dochazard --version
.venv/bin/python -m dochazard --version
```

Both entry points are supported.

## Fedora notes

Fedora may mark the system Python as externally managed. Use a virtual
environment instead of installing into the system interpreter:

```bash
sudo dnf install python3 python3-pip python3-virtualenv
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Optional validators:

```bash
sudo dnf install qpdf poppler-utils mupdf-tools
```

Missing optional tools only produce `WARN` lines in `dochazard doctor`.

## Troubleshooting

| Symptom | Resolution |
|---|---|
| `No module named dochazard` | Activate the virtual environment and run `pip install -e .` |
| `No module named typer` | Reinstall with `pip install -e .` |
| `python3: command not found` | Install Python 3.12+ and ensure it is on `PATH` |
| `externally-managed-environment` | Use a virtual environment |
| `doctor` reports output directory failure | Choose a writable `output_dir` in `dochazard.toml` or with environment variables |
| Optional tool reported missing | Install it or ignore the warning; 0.3 does not require it |

## Uninstallation

```bash
pip uninstall dochazard
```

Generated artifacts are not removed automatically.
