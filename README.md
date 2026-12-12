# DPR-Sentinel

Evidence-linked Detailed Project Report (DPR) review assistant for **NHAI Innovation Hackathon 8.0**.

DPR-Sentinel validates technical schedules and checks cross-document consistency across DPR reports, technical schedules, BOQs, and drawing text layers, producing structured, provenance-linked review observations for human officers.

> **Important:** All outputs are machine-generated for review by the NHAI officer. This tool assists officers and does not replace human appraisal.

## Confidentiality & Offline Operation

- Sample DPR material must stay inside `./data/`, which is gitignored and never committed.
- All checks are deterministic by default (`LLM_MODE=none`). No external calls or telemetry are enabled.

## Prerequisites

- Python 3.11
- Place sample DPR files in `./data/`

## Setup & Commands

Using GNU Make (Linux/macOS/Git Bash with make):
```bash
make setup
make test
make demo
make bench
```

On Windows PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 setup
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 test
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 demo
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 bench
```

## Architecture & Documentation

- [Design Contract](docs/DESIGN.md)
- [Progress Log](docs/PROGRESS.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Accuracy Report](docs/accuracy.md)
