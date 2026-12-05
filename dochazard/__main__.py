"""Allow ``python -m dochazard`` to behave like the ``dochazard`` executable."""

from __future__ import annotations

from dochazard.cli import app


def main() -> None:
    app()


if __name__ == "__main__":
    main()
