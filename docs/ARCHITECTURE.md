# DPR-Sentinel — System Architecture

## End-to-End Pipeline

```mermaid
flowchart LR
  A["DPR Package (PDF, XLSX)"] --> B["M1 Ingest: PyMuPDF text + pdfplumber cell bboxes + openpyxl cells + CAD/OCR guards"]
  B --> C["M3 Extract: schedules, report tables, summaries, BOQ, TCS, curves, drawing text"]
  C --> D["M2 Normalize: chainage + basis, units, span parser, YAML structure taxonomy"]
  D --> E[("Canonical SQLite Store (out/dprsentinel.db)")]
  E --> F["M4 Matcher: windowed scoring + SciPy Hungarian assignment"]
  F --> G["M5 Rule Engine: CH, XD, BQ, CP, GD"]
  R["rules/nhai_dpr_v0_1.yaml (versioned, clause-linked)"] --> G
  G --> H["M6 Observe: severity matrix, templates, strict grounding check"]
  H --> I["M7 Streamlit Officer Workbench: side-by-side PDF/Excel viewer + Accept/Reject/Edit"]
  I --> J["Export: XLSX Review Report + JSON Schema v1.0"]
  L[("Optional LLM (default: none)")] -. "reword only (gated by grounding check)" .-> H
  E -. "copied read-only" .-> M["M8 Fault-Injection Benchmark -> docs/accuracy.md"]
```

## Module Map

| Package | Milestone | Responsibility |
|---|---|---|
| `src/dprsentinel/ingest/` | M1 | Read-only PDF (`pymupdf` + `pdfplumber`) and Excel (`openpyxl`) ingestion with exact `[x0, y0, x1, y1]` / `Sheet!Cell` provenance, per-page vector density guard, CAD drawing thin mode, OCR fallback hook, and `out/extraction_report.json`. |
| `src/dprsentinel/normalize/` | M2 | Total-function chainage parser (preserving `design`/`existing` basis), unit harmonizer, span-arrangement parser, and YAML-backed structure taxonomy; returns structured failures and never raises on malformed inputs. |
| `src/dprsentinel/extract/` | M3 | Generic table reconstruction (multi-row header collapse, shifted Word-column alignment, split `Nos. x Span` capture, cross-page heading carry-forward) and extractors for structures, structure summaries, project parameters, TCS sections, BOQ abstracts/recaps, alignment curves, and CAD drawing text layers. |
| `src/dprsentinel/store/` | M1–M7 | SQLite canonical store (`documents`, `elements`, `structures`, `structure_summaries`, `project_params`, `boq_items`, `tcs_sections`, `alignment_curves`, `matches`, `findings`, `reviews`, `rule_runs`, `extraction_issues`) preserving officer reviews across idempotent re-runs. |
| `src/dprsentinel/match/` | M4 | Windowed scoring (`0.45` chainage + `0.25` type + `0.20` dimension + `0.10` ID) solved via `scipy.optimize.linear_sum_assignment` with strict same-basis enforcement and ambiguous/unmatched reporting. |
| `src/dprsentinel/validate/` | M5 | Versioned YAML rule pack (`rules/nhai_dpr_v0_1.yaml`) and deterministic rule registry covering `CH-001..005`, `XD-001..006`, `BQ-001..006`, `CP-001..003`, and `GD-001..008`. |
| `src/dprsentinel/observe/` | M6 | Severity grading, deterministic templates, grounding check rejecting any ungrounded number/chainage/identifier, Pydantic Findings Schema v1.0 validation, and XLSX/JSON exporters with persistent Hard Rule 6 banners. |
| `src/dprsentinel/llm/` | M6 | Pluggable `LLM_MODE=none|local|remote` interface (default `none`); never decides pass/fail, severity, or matching. |
| `src/dprsentinel/ui/` | M7 | Streamlit officer review workbench with severity/category/status filters, side-by-side highlighted PDF & Excel context evidence viewer, officer Accept/Reject/Edit persistence, and live XLSX/JSON downloads. |
| `src/dprsentinel/bench/` | M8 | Reproducible seeded fault-injection benchmark (6 fault categories on copied DB), gold-sample extraction evaluation, and automated `docs/accuracy.md` report generation. |
