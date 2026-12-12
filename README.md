# DPR-Sentinel

**Evidence-linked Detailed Project Report (DPR) review assistant for NHAI Innovation Hackathon 8.0.**

DPR-Sentinel ingests National Highway DPR packages (Technical Schedules A–D, Main & Specialist Reports, TCS Schedules, BOQ / Cost Estimate Excel workbooks, Alignment Curve Reports, and thin CAD text layers), builds a provenance-linked canonical SQLite model, runs deterministic cross-document & code-compliance checks, and presents prioritized findings in an interactive Streamlit Officer Review Workbench.

> **Machine-generated — for review by the officer.** DPR-Sentinel assists NHAI appraisal officers; it never replaces human judgment and is not a general document chatbot.

---

## Key Guarantees

- **No evidence, no finding:** Enforced at schema level (Pydantic Findings Schema v1.0 requires `len(evidence) >= 1` with document, page/sheet, bounding box or cell locator, extracted value, raw text, method, and confidence).
- **Deterministic-first & offline by default:** `LLM_MODE=none` is the default. Matching, tolerances, arithmetic, and pass/fail are 100% deterministic. Streamlit telemetry is disabled in `.streamlit/config.toml`.
- **Grounded text:** Every number, chainage, and code identifier in generated observations is verified against structured evidence/requirements (`check_grounding`).
- **No invented IRC/MoRTH thresholds:** All code rules live in [rules/nhai_dpr_v0_1.yaml](rules/nhai_dpr_v0_1.yaml) with `source`, `clause`, and `verified: false` until domain-expert sign-off. Rules lacking published thresholds in reference files remain `status: needs_expert_input`.
- **Confidentiality:** Place sample DPR files only inside `./data/`, which is gitignored (`data/*`, `!data/.gitkeep`). Source documents are strictly read-only.

---

## Quick Start

### Prerequisites
- Python **3.11**
- Sample DPR files placed inside `./data/` (supports `.pdf` and `.xlsx`, including unpacked folders under `./data/unpacked/`)

### Linux / macOS / Git Bash (GNU Make)
```bash
make setup          # create .venv and install package + dev deps
make test           # run full unit & acceptance test suite (116 tests)
make test-extract   # run M3 gold-sample extraction accuracy evaluation
make demo           # ingest ./data, run validation, export JSON/XLSX, launch Review UI
make bench          # run reproducible fault-injection benchmark -> docs/accuracy.md
make lint           # run ruff static checks
```

### Windows PowerShell
```powershell
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 setup
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 test
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 test-extract
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 demo
powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 bench
```

### Fast UI Re-launch (reusing already-ingested DB)
```bash
.venv/Scripts/python.exe -m dprsentinel demo --data-dir data --out-dir out --skip-ingest
```

### Headless Pipeline (no browser UI)
```bash
.venv/Scripts/python.exe -m dprsentinel demo --data-dir data --out-dir out --no-ui
```

---

## Configuration & Extensibility

- **Layout & taxonomy profile:** [config/profiles/default.yaml](config/profiles/default.yaml) (document role keywords, structure taxonomy synonyms, BOQ header hints, CAD/vector guards — zero hardcoded sample filenames in Python code).
- **Matcher weights & window:** [config/matcher.yaml](config/matcher.yaml) (`window_m: 50.0`, weights `0.45 / 0.25 / 0.20 / 0.10`, `min_score: 0.60`, `ambiguous_score: 0.72`).
- **Validation tolerances:** [config/tolerances.yaml](config/tolerances.yaml).
- **Versioned rule pack:** [rules/nhai_dpr_v0_1.yaml](rules/nhai_dpr_v0_1.yaml).

### Enabling Optional Local LLM Rewording
DPR-Sentinel runs 100% offline with `LLM_MODE=none` by default. To enable optional rewording against a local OpenAI-compatible server (gated by the M6 grounding check):
```bash
export LLM_MODE=local
export LOCAL_LLM_URL=http://localhost:11434/v1/chat/completions
export LOCAL_LLM_MODEL=llama3.1
```

### Adding a New Rule (3 Steps)
1. Declare the rule in `rules/nhai_dpr_v0_1.yaml` with `id`, `family`, `base_severity`, `source`, `clause`, `verified: false`, `status`, and `params`.
2. Implement and register a validator function with `@register_rule("XX-NNN")` under `src/dprsentinel/validate/`.
3. Add at least one positive and one negative unit test in `tests/test_m5_rules.py`.

---

## Documentation

- [Concept Note & Technical Documentation](docs/CONCEPT_NOTE_AND_TECHNICAL_DOCUMENTATION.md)
- [Architecture Diagram & Module Map](docs/ARCHITECTURE.md)
- [Design Contract (Schema v1.0)](docs/DESIGN.md)
- [Performance & Accuracy Assessment](docs/accuracy.md)
- [Phase 0 Data Inventory](docs/data_inventory.md)
- [5-Minute Demo Script](docs/DEMO.md)
- [Progress Log](docs/PROGRESS.md)
- [Assumptions](docs/ASSUMPTIONS.md)
