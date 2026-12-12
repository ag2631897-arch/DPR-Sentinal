# DPR-Sentinel — Progress Log

## Phase 0 — Repository Setup & Data Inventory
- **Status:** Complete
- **Completed:**
  - Initialized repository structure per `docs/DESIGN.md` and agent contract.
  - Configured `.gitignore` to exclude `./data/*` (except `.gitkeep`), `./out/`, databases, and caches (Hard Rule 3).
  - Disabled Streamlit usage telemetry via `.streamlit/config.toml`.
  - Installed Python 3.11.9 virtual environment (`.venv`) with core dependencies (`pymupdf`, `pdfplumber`, `openpyxl`, `pandas`, `pydantic`, `rapidfuzz`, `scipy`, `pyyaml`, `streamlit`, `pytest`, `ruff`).
  - Unpacked sample DPR archive (`NH-753B Sagbara–Netrang`) under read-only `./data/unpacked/` (15 files across 5 folders).
  - Completed full Phase 0 profiling and wrote `docs/data_inventory.md`.
  - **Gate G1 Passed:** All core Schedules (A–D, TCS Schedule) and Reports (Main Report, Traffic, Pavement) are digital PDFs with extractable tables, accompanied by structured Excel BOQ (`Cost Estimate`) and alignment (`Curve Reports`) workbooks. Full 5-family rule scope confirmed.

## Milestones
- [x] Phase 0 — Data Inventory (`docs/data_inventory.md`)
- [x] M1 — Ingestion and provenance
- [x] M2 — Normalization library
- [x] M3 — Extraction & gold evaluation
- [x] M4 — Cross-document matcher
- [x] M5 — Rule engine and rules (`CH`, `XD`, `BQ`, `CP`, `GD`)
- [x] M6 — Observations, severity, and grounding check
- [x] M7 — Streamlit Review UI & exports (XLSX/JSON)
- [x] M8 — Fault-injection benchmark & accuracy report
- [x] M9 — Docs and packaging (`make demo` from clean checkout)

## M3–M9 Summary
- **M3:** Deterministic PDF/Excel extractors (492 structures, 27 summaries, 69 project params, 305 TCS sections, 253 BOQ items, 247 alignment curves); 100% precision/recall on 32-row synthetic gold set and 100% recall on 38-row real sample Gate G2 spot-check.
- **M4:** Windowed Hungarian matcher (`scipy.optimize.linear_sum_assignment`) with same-basis enforcement (`schedule_b <-> main_report` 35/35 matched, `schedule_b <-> boq` 176 matched / 3 ambiguous / 6 unmatched).
- **M5–M6:** Versioned YAML rule pack (`rules/nhai_dpr_v0_1.yaml`), 5 rule families (`CH`, `XD`, `BQ`, `CP`, `GD`), strict Findings Schema v1.0, grounding check (0/66 ungrounded warnings), pluggable `LLM_MODE=none` default, and XLSX/JSON exporters with persistent Hard Rule 6 banner.
- **M7:** Streamlit Officer Review Workbench (`src/dprsentinel/ui/app.py`) with side-by-side PDF bbox highlights, Excel row context tables, Accept/Reject/Edit persistence, and live report exports.
- **M8:** Seeded fault-injection benchmark (`seed=20261212`, 30/30 recall across 6 fault categories), full manual audit of all 66 unmodified findings (63 valid, 2 invalid = 3.0% FPR, 1 advisory), and measured throughput (488.88 pages/min ingestion, 0.13 s validation) written to `docs/accuracy.md`.
- **M9:** Finalized `docs/CONCEPT_NOTE_AND_TECHNICAL_DOCUMENTATION.md`, `docs/ARCHITECTURE.md`, `docs/DEMO.md`, `README.md`, `Dockerfile`, and clean-checkout verification.

## M1–M2 Summary
- Implemented `src/dprsentinel/schemas.py` enforcing Findings Schema v1.0 contract (Hard Rules 1, 2, 6, 8).
- Implemented `src/dprsentinel/ingest/` (PyMuPDF text blocks + `pdfplumber` cell-level table bboxes + per-page vector density guard + CAD drawing thin mode + OCR fallback hook + openpyxl read-only Excel cell provenance with `#REF!`/`#VALUE!`/`#N/A` surfacing + `out/extraction_report.json`).
- Implemented `src/dprsentinel/store/db.py` (canonical SQLite store with idempotent re-runs preserving officer review decisions).
- Implemented `src/dprsentinel/normalize/` (chainage parser with basis preservation, unit harmonization, span arrangement parser, YAML-backed structure taxonomy; never raises on malformed inputs).
- Verified 90/90 unit and acceptance tests passing (`pytest`), including 20-cell PDF region retrieval on synthetic and real sample PDFs, and `ruff` clean.

## Adaptations to `docs/DESIGN.md`
1. **PyMuPDF import & CAD vector guard (M1):** PyMuPDF 2.2 deprecates `import fitz`; code uses `import pymupdf`. CAD-exported drawing PDFs (e.g., `NH 753B TCS -02-09-2026.pdf`, `Plan & Profile.pdf`, `Road Furniture Drawing.pdf`) trigger `pdfminer.psexceptions.PSSyntaxError` in `pdfplumber` and hang grid table finders due to thousands of vector paths. M1 ingestion detects CAD/oversized sheets (`>3000` vector drawings, page size `>1200 pt`, or file size `>50 MB`), skips grid table extraction on those sheets, uses PyMuPDF for text-layer + bbox extraction, and logs parser notes to `out/extraction_report.json`.
2. **OCR fallback policy (M1):** Because Gate G1 confirmed digital PDFs for all core schedules and reports, OCR is implemented as a clean optional fallback hook (triggered only when page char count < threshold and OCR engine is available; otherwise records an un-OCR'd scanned page in `out/extraction_report.json` and emits an Advisory `needs_verification: true` finding per Hard Rule 7).
3. **Excel workbook multi-sheet & error-token handling (M1/M3/M5):** Real DPR Excel workbooks contain dozens of sheets including active abstracts, measurements, recap sheets, curve reports, and sometimes legacy/stale sheets or Excel formula errors (`#REF!`, `#VALUE!`, `#N/A`). Ingestion preserves sheet/cell provenance (`sheet!A1`), detects Excel formula error tokens explicitly, and classifies active sheets via `config/profiles/*.yaml` (no hardcoded sample filenames).
4. **GD rule thresholds strictly from `./data/` (M5, Hard Rule 2):** Thresholds explicitly present in the sample DPR documents (e.g., Schedule B §2.6.2 underpass clearances citing `IRC:SP:84-2019` Cl. 2.10.2; Schedule B §§1.1, 1.2, 2.5.5 carriageway/median/shoulder widths; `Curve Reports` `K Values` sheet) are encoded in `rules/*.yaml` with `verified: false` and exact document/clause provenance. Any GD rule whose threshold table is not explicitly printed in `./data/` is defined with `status: needs_expert_input` (inactive).

## Blockers
- GNU `make` is not installed on this Windows host; `scripts/tasks.ps1` provides identical targets locally while `Makefile` is kept synchronized for clean-checkout evaluation.
- Tesseract binary is not installed on PATH; not blocking since Gate G1 passed (digital PDFs).
