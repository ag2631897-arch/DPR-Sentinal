param(
    [Parameter(Position = 0)]
    [ValidateSet("help", "setup", "test", "test-extract", "lint", "demo", "bench", "clean")]
    [string]$Task = "help"
)

$ErrorActionPreference = "Stop"
$Python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"

switch ($Task) {
    "help" {
        Write-Host "Targets: setup, test, test-extract, lint, demo, bench, clean"
    }
    "setup" {
        py -3.11 -m venv .venv
        & $Python -m pip install --upgrade pip
        & $Python -m pip install -e ".[dev]"
    }
    "test" {
        & $Python -m pytest
    }
    "test-extract" {
        & $Python -m pytest -m extract -s
    }
    "lint" {
        & $Python -m ruff check src tests
    }
    "demo" {
        & $Python -m dprsentinel demo --data-dir data --out-dir out
    }
    "bench" {
        & $Python -m dprsentinel.bench
    }
    "clean" {
        foreach ($dir in @("out", ".pytest_cache", ".ruff_cache")) {
            if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
        }
    }
}
