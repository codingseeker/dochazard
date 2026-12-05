PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PACKAGE := dochazard

.PHONY: help install test lint format typecheck check clean build

help:
	@echo "make install    Create .venv and install the package with dev tools"
	@echo "make test       Run the test suite"
	@echo "make lint       Run Ruff checks"
	@echo "make format     Format the code with Ruff"
	@echo "make typecheck  Run mypy"
	@echo "make check      Run lint, typecheck and tests"
	@echo "make build      Build source and wheel distributions"
	@echo "make clean      Remove caches and build artifacts"

install:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install --upgrade pip
	$(BIN)/pip install -e '.[dev]'

test:
	$(BIN)/pytest

lint:
	$(BIN)/ruff check .

format:
	$(BIN)/ruff format .

typecheck:
	$(BIN)/mypy $(PACKAGE)

check: lint typecheck test

build:
	$(BIN)/python -m build

clean:
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type d -name '*.egg-info' -prune -exec rm -rf {} +
