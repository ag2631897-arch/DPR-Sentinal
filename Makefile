# DPR-Sentinel Makefile
# On Windows without GNU make, run: powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 <target>

PYTHON ?= .venv/Scripts/python.exe
PYTEST ?= $(PYTHON) -m pytest
RUFF ?= $(PYTHON) -m ruff

.PHONY: help setup test test-extract lint demo bench clean

help:
	@echo "Targets: setup, test, test-extract, lint, demo, bench, clean"

setup:
	py -3.11 -m venv .venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTEST)

test-extract:
	$(PYTEST) -m extract -s

lint:
	$(RUFF) check src tests

demo:
	@echo "DPR-Sentinel pipeline + UI target (wired from M1 onward)"
	$(PYTHON) -m dprsentinel --help

bench:
	$(PYTHON) -m dprsentinel.bench

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in [pathlib.Path('out'), pathlib.Path('.pytest_cache'), pathlib.Path('.ruff_cache')]]"
