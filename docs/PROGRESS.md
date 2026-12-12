# DPR-Sentinel — Progress Log

## Phase 0 — Repository Setup & Data Inventory
- **Status:** Waiting on sample DPR data in `./data/`
- **Completed:**
  - Initialized repository structure per `docs/DESIGN.md` and agent contract.
  - Configured `.gitignore` to exclude `./data/`, `./out/`, databases, and caches (Hard Rule 3).
  - Disabled Streamlit usage telemetry via `.streamlit/config.toml`.
  - Installed Python 3.11.9 virtual environment (`.venv`) with core PDF/Excel/data/testing dependencies.
  - Placed architecture contract at `docs/DESIGN.md`.
- **Next:**
  - Place sample DPR files in `./data/` (gitignored).
  - Run Phase 0 Data Inventory and write `docs/data_inventory.md`.
  - Check Decision Gate G1 (digital PDFs vs scanned PDFs; install OCR extras if needed).

## Milestones
- [ ] Phase 0 — Data Inventory (`docs/data_inventory.md`)
- [ ] M1 — Ingestion and provenance
- [ ] M2 — Normalization library
- [ ] M3 — Extraction & gold evaluation
- [ ] M4 — Cross-document matcher
- [ ] M5 — Rule engine and rules (`CH`, `XD`, `BQ`, `CP`, `GD`)
- [ ] M6 — Observations, severity, and grounding check
- [ ] M7 — Streamlit Review UI & exports (XLSX/JSON)
- [ ] M8 — Fault-injection benchmark & accuracy report
- [ ] M9 — Docs and packaging (`make demo` from clean checkout)

## Adaptations to `docs/DESIGN.md`
- None yet (pending Phase 0 data inventory).

## Blockers
- Sample DPR package not yet present in `./data/`.
- GNU `make` is not installed on this Windows machine; `scripts/tasks.ps1` mirrors `Makefile` targets locally while `Makefile` is kept up to date for cross-platform/clean-checkout use.
- Tesseract binary is not currently installed on PATH; if Gate G1 reveals scanned PDFs, we will install OCR extras (`rapidocr-onnxruntime` or Tesseract).
