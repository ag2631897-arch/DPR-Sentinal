# DPR-Sentinel — Concept Note and Technical Documentation

*NHAI Innovation Hackathon 8.0 Submission Package. All metrics reported below are derived strictly from measured runs (`make bench` and `make test-extract`).*

---

# PART A — CONCEPT NOTE

## 1. Problem

A National Highway Detailed Project Report (DPR) spans hundreds to thousands of pages across technical schedules (Schedules A–D), main and specialist reports (traffic, pavement), Typical Cross Sections (TCS), Bills of Quantities (BOQ / Cost Estimates), horizontal/vertical alignment curve sheets, and engineering drawings. Pre-scrutiny review is largely manual and sample-based. Observation depth varies with reviewer workload and experience; cross-document consistency errors (shifted chainages, conflicting bridge spans, mismatched summary counts, broken Excel formulas, or stale copy-pasted clauses) routinely slip past manual spot checks and surface only during bid appraisal or construction as Change of Scope claims.

## 2. Proposed Solution

**DPR-Sentinel** is an **evidence-linked review assistant** for NHAI appraisal officers. It ingests a DPR package, constructs a provenance-tracked canonical model of its technical schedules, reports, BOQs, and alignment data, runs deterministic validation rules over that model, and generates prioritized, schema-validated observations for human officer review.

DPR-Sentinel is deliberately **not** a document chatbot. Every finding must carry verifiable source evidence (document, page/sheet, bounding box or cell reference, extracted value, raw text, method, and confidence), cites the applicable requirement or clause, grades severity (`Critical`, `Major`, `Minor`, `Advisory`), and proposes a compliance action. Every UI screen and exported report carries the persistent label **"Machine-generated — for review by the officer"**, and every finding defaults to `review.status = pending`.

## 3. Methodology

1. **Ingest (M1):** PDFs are parsed with PyMuPDF (text blocks + coordinates) and `pdfplumber` (cell-level table bounding boxes), protected by a per-page vector-density guard and CAD drawing thin-extraction mode; Excel workbooks are read via `openpyxl` (`read_only=True, data_only=True`) with exact `Sheet!Cell` provenance and explicit surfacing of `#REF!`/`#VALUE!`/`#N/A` errors. Any low-text/scanned page or parser issue is logged to `out/extraction_report.json` and never dropped silently.
2. **Normalize (M2):** Chainages (`Km 12+340`, `116+670.00m`, `CH 12/340`, `12.340 km`, bare numeric metres) are converted to canonical metres while preserving `chainage_basis` (`design` vs `existing`). Units, span arrangements (`3 x 35.35`, `4x30 + 4x35 + 4x30`), and structure types are harmonized via `config/profiles/default.yaml`. Malformed inputs always return structured failures and never crash the pipeline.
3. **Extract (M3):** Deterministic table reconstructors handle multi-row merged headers, shifted Word borders, split `Nos. | x | Span` columns, and cross-page section headings to populate canonical tables for structures, structure summary counts, project parameters, TCS sections, BOQ items, alignment curves, and thin CAD drawing text callouts.
4. **Match (M4):** Structures sharing the same `chainage_basis` are linked one-to-one across Schedule B, Main Report, and BOQ using windowed scoring (`0.45 * chainage_proximity + 0.25 * type_match + 0.20 * dimension_similarity + 0.10 * id_similarity` within a configurable 50 m window) solved via `scipy.optimize.linear_sum_assignment`. Unmatched and ambiguous pairs are surfaced explicitly.
5. **Validate (M5):** A deterministic rule engine executes five rule families (`CH` Chainage Integrity, `XD` Cross-Document Consistency, `BQ` BOQ Arithmetic & Quantity, `CP` Completeness, and `GD` Geometric & Cross-Section Code Compliance) from a versioned YAML rule pack (`rules/nhai_dpr_v0_1.yaml`). Every `GD` rule carries `source`, `clause`, and `verified: false` until signed off by a domain expert; rules lacking published thresholds in the project reference material remain `status: needs_expert_input` (inactive).
6. **Observe & Ground (M6):** Findings are assembled from deterministic templates, graded by severity, validated against Pydantic **Findings Schema v1.0** (enforcing `len(evidence) >= 1`), and verified by a **grounding check** ensuring every number, chainage, and standard identifier appears in the finding's evidence, requirement, or computed fields. An optional pluggable LLM rewording layer (`LLM_MODE=none|local|remote`, default `none`) is strictly subordinate to this grounding gate.
7. **Review & Export (M7):** An officer inspects filtered findings in a Streamlit workbench featuring side-by-side highlighted PDF page renders and Excel cell context tables, records Accept/Reject/Edit decisions with comments and timestamps, and exports XLSX and JSON review reports.

## 4. Technology Stack

Python 3.11; PyMuPDF (`pymupdf`) and `pdfplumber` for PDF parsing and bounding-box rendering; `openpyxl` and `pandas` for Excel BOQ and curve reports; SQLite (`CanonicalStore`) for persistent provenance and review storage; `rapidfuzz` and `scipy` (`linear_sum_assignment`) for entity matching; `pydantic` v2 for schema enforcement; `PyYAML` for profiles and versioned rule packs; `streamlit` for the officer review workbench; `pytest` and `ruff` for testing and linting; optional pluggable LLM provider (`LLM_MODE=none` by default).

## 5. Intended Application in NHAI Workflow

DPR submission → automated local pre-scrutiny by DPR-Sentinel → officer reviews prioritized findings (`Critical` first) with side-by-side PDF/Excel evidence → accepted observations issued to DPR consultant with exact page/cell citations and compliance actions → revised DPR re-checked idempotently on resubmission. Appraisal Committees and Project Directors retain full decision authority while mechanical cross-checking shifts from manual sampling to 100% deterministic coverage.

## 6. Reliability Guarantees

- **No evidence, no finding:** Enforced in Pydantic schema validation (`min_length=1` on `evidence`), not by convention.
- **Deterministic decisions:** Matching, arithmetic, tolerances, pass/fail, and severity are 100% deterministic and reproducible; the LLM never decides.
- **Grounded wording:** Every number, chainage, and code identifier in generated text is checked against structured evidence/requirements; ungrounded LLM rewordings are automatically rejected back to template text.
- **No fabricated standards:** Code thresholds exist solely in `rules/*.yaml` with provenance clauses, `verified: false` UI badges, and `needs_expert_input` inactive guards where reference tables are absent.
- **Offline confidentiality:** Runs completely locally with `LLM_MODE=none` and Streamlit telemetry disabled; zero external document transmission.

## 7. Innovation

- **Chainage-aware cross-document entity matching** using weighted multi-attribute similarity and Hungarian optimal assignment across heterogeneous PDF schedules, narrative reports, and Excel BOQs while enforcing `design` vs `existing` basis separation.
- **Versioned, clause-linked YAML rule packs** separating engineering policy from code, with explicit expert-verification status and audit trails (`rule_pack_version` stamped on every finding).
- **Automated grounding gate** eliminating hallucinated figures even if an optional local LLM rewording model is enabled.
- **Reproducible fault-injection benchmark** reporting extraction accuracy, fault-category recall, manual false-positive rate, and throughput independently.

## 8. Scalability and Sustainability

- Stateless, document-parallel ingestion and lightweight SQLite/DuckDB storage scale cleanly across multi-volume DPRs and batch appraisal queues.
- Adding a new NHAI circular or IRC check requires only a YAML rule entry, a registered Python validator, and positive/negative tests.
- Zero per-token API costs and full on-premises deployability under `LLM_MODE=none`.
- Canonical provenance schema cleanly extends to CAD computer vision and GIS/BIM layers without altering the downstream matcher, rule engine, or UI.

## 9. Limitations

1. **Drawing coverage is thin (text-layer prototype only):** CAD PDFs (`Plan & Profile`, `Road Furniture`, `TCS` drawings) are parsed only via embedded text layers on sampled/all sheets; geometric vector callout interpretation via computer vision is out of scope for this prototype.
2. **Partial IRC/MoRTH rule pack awaiting domain sign-off:** Four `GD` rules (`GD-002`, `GD-005`, `GD-006`, `GD-008`) are active using thresholds explicitly present in the sample DPR documents and remain marked `verified: false`; four additional `GD` rules (`GD-001`, `GD-003`, `GD-004`, `GD-007`) and `BQ-006` remain `status: needs_expert_input` until highway engineers provide verified reference tables.
3. **Retained existing structures without design chainage:** Structures listed only by `existing` chainage in one schedule and by `design` chainage in another (e.g., Dhamani Khadi retained Minor Bridge) cannot be matched without an explicit existing-to-design chainage equation table, accounting for the 2 observed false positives (3.0%).
4. **OCR dependency for purely scanned DPRs:** All core schedules and reports in the test DPR were digital PDFs; scanned image-only DPRs require enabling the optional OCR backend (`pytesseract` / `rapidocr-onnxruntime`) and will carry lower extraction confidence automatically flagged as Advisory.
5. **Pairwise finding repetition:** Discrepancies affecting a single physical structure across three sources are currently raised per document pair; entity-level grouping across 3+ sources is planned for v0.2.

---

# PART B — TECHNICAL DOCUMENTATION

## 1. Solution Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) and [DESIGN.md](DESIGN.md) for the full Mermaid architecture diagram, canonical table definitions, and Findings Schema v1.0 contract. Core pipeline stages: `ingest` → `extract` → `normalize` → `store` → `match` → `validate` → `observe` → `ui / export` + `bench`.

## 2. Validation Logic & Worked End-to-End Example

### Rule Families & Severity Matrix
- **CH (`CH-001..005`):** Chainage parsing, monotonicity/overlap, project limits, section-length sum checks, and inter-section gaps.
- **XD (`XD-001..006`):** Unmatched structures across documents, type mismatches, chainage deltas (`>1 m` Minor, `>10 m` Major), span/width/skew mismatches (`>1%` Minor, `>5%` Major; Major Bridge span >15% Critical), summary count conflicts, and project-parameter / governing-manual conflicts.
- **BQ (`BQ-001..006`):** Quantity × rate vs amount arithmetic, Excel `#REF!`/`#VALUE!`/`#N/A` formula errors, subtotal sums, duplicate BOQ rows, BOQ vs schedule structure counts, and cross-sheet unit consistency for SOR codes.
- **CP (`CP-001..003`):** Missing mandatory schedule fields, missing expected DPR components, and row-level GAD reference checks.
- **GD (`GD-001..008`):** Geometric and cross-section compliance driven strictly by `rules/nhai_dpr_v0_1.yaml`.
- **Severity grading:** `Critical` (safety/scope/major structural discrepancy/broken BOQ totals/conflicting governing IRC manuals), `Major` (material mismatch > tolerance), `Minor` (small 1–10 m shift or rounding/unit issue), `Advisory` (low extraction confidence `< 0.70` downgrade or completeness verification note).

### Worked End-to-End Example (Real Finding `OBS-000019`)
- **Source A (`D09`, `Schedule B (NH-753B).pdf`, Page 41, Table 3, row 4):** Major Bridge at Design Ch. `135+540`, `Proposed Span Arrangement = 2 x 35` (`70.0 m` total span), extracted via `pdfplumber_table` with cell bounding box and confidence `0.96`.
- **Source B (`D01`, `Cost Estimate - Road works (R4) (15.09.2026).xlsx`, Sheet `Bridge`, cell `E33`):** Major Bridge at Design Ch. `135540` (`135+540`), `Proposed structure = 2 x 20` (`40.0 m` total span), extracted via `openpyxl_structure_parser` with confidence `0.97`.
- **Matching Score (M4):** `chainage_proximity = 1.00` (0 m delta) × `0.45` + `type_match = 1.00` (`major_bridge`) × `0.25` + `dimension_similarity = 0.571` (`1 - 30/70`) × `0.20` + `id_similarity = 1.00` × `0.10` = **`0.914`** (accepted match).
- **Rule Fired (M5):** **`XD-004`** (Dimension mismatch). Computed `delta = 30.0 m` (`42.86%` relative difference, exceeding `5%` Major threshold and `15%` Major Bridge structural escalation threshold).
- **Severity & Grounding (M6):** Graded **`Critical`** due to material structural span discrepancy on a Major Bridge affecting safety and project cost; `confidence = 0.96`; **grounding check passed (`0` ungrounded tokens)**; `text_source = template`; `machine_generated = true`; `review.status = pending`.
- **Generated Observation:** *"For major_bridge at 135+540, span arrangement is 2x35 (70 m total) in Schedule B (NH-753B).pdf (Page 41, Table 3, row 4, col 3) versus 2x20 (40 m total) in Cost Estimate - Road works (R4) (15.09.2026).xlsx (Sheet 'Bridge', cell E33), differing by 30 m (42.9%, match score 0.91)."*
- **Suggested Action:** *"Reconcile span arrangement between the technical schedule and BOQ/report; confirm against the GAD."*

## 3. Performance and Accuracy Assessment

Full machine-generated results live in [accuracy.md](accuracy.md) (produced by `make bench` and `make test-extract`).

### 3.1 Extraction Accuracy

**Real Sample DPR Spot-Check (Gate G2, 38 hand-verified rows: 30 Schedule B structures + 8 BOQ `Abs-MCW(RE)` items):**

| Field | Matched / Total | Recall | Notes |
|---|---:|---:|---|
| Chainage | 30 / 30 | 100.0% | Exact match within 1 m |
| Structure type | 30 / 30 | 100.0% | Canonical YAML taxonomy |
| Span arrangement | 28 / 28 | 100.0% | Includes multi-term & split `Nos. x Span` |
| Deck / Roadway width | 28 / 28 | 100.0% | Includes twin-deck `2 x 12.775` parsing |
| BOQ qty / rate / amount | 8 / 8 | 100.0% | Exact Q, R, A values |

**Clean-Checkout Synthetic Gold Suite (`tests/gold/synthetic_dpr_gold.json`, 32 labelled rows via `make test-extract`):** 100.0% precision and 100.0% recall across Chainage (20/20), Structure type (20/20), Span (20/20), Width (17/17), BOQ Q/R/A (8/8), and Project parameters (4/4).

### 3.2 Validation Recall by Injected Fault Type (Seed `20261212`, N = 5 per type)

| Fault Type | Target Rule(s) | Injected | Detected | Recall |
|---|---|---:|---:|---:|
| Chainage shift (small 5–8 m & large 15–30 m) | `XD-003` | 5 | 5 | 100.0% |
| Dimension change (+25% span perturbation) | `XD-004` | 5 | 5 | 100.0% |
| Structure removed from technical schedule | `XD-001` | 5 | 5 | 100.0% |
| Duplicated BOQ item | `BQ-003` | 5 | 5 | 100.0% |
| BOQ arithmetic error (`qty x rate != amount`) | `BQ-001` | 5 | 5 | 100.0% |
| Out-of-range code parameter (`GD-005/006/008`) | `GD-005/006/008` | 5 | 5 | 100.0% |
| **Total** | — | **30** | **30** | **100.0%** |

### 3.3 False Positives on Unmodified Sample DPR

- **Findings raised:** 66 (`Critical`: 21, `Major`: 17, `Minor`: 27, `Advisory`: 1; 0 grounding warnings)
- **Manual line-by-line review:** 63 valid (95.5%), **2 invalid / false positives (3.0% FPR)**, 1 unclear/advisory (1.5%).
- **Main false-positive cause:** One retained existing Minor Bridge (Dhamani Khadi) is tabulated only by Existing Chainage in Schedule B §7.3.4 while listed under Design Chainage `150+247` in BOQ, causing an unmatched BOQ row (`OBS-000012`) and a 25 vs 26 design-count mismatch (`OBS-000023`).

### 3.4 Throughput

- **Hardware:** Windows 10 (AMD64), Intel64 Family 6 Model 186 Stepping 2, 16 logical CPUs, Python 3.11.9
- **Ingestion:** 13 documents, 734 pages/sheets, 434,328 provenance elements in **90.08 s** (**488.88 pages/min**)
- **Matching + Validation + Grounding:** **0.13 s**

*Scope disclaimer: The fault-injection benchmark evaluates deterministic validation logic on injected faults in the canonical store, and extraction accuracy is measured separately on labelled rows. These numbers are not a claim of universal performance on arbitrary unseen DPR formats or degraded scans.*

## 4. Limitations

See Part A Section 9 above (CAD drawing text-layer scope, unverified/inactive GD rules pending expert sign-off, existing-vs-design chainage equation gaps on retained bridges, OCR requirement for scanned packages, and pairwise finding deduplication).

## 5. Potential for Further Development

1. Computer vision and dimension-callout extraction on GADs, Plan & Profile sheets, and Typical Cross Section CAD drawings.
2. GIS/BIM integration (KMZ/LandXML alignment geometry verification directly against schedule chainages).
3. Full IRC and MoRTH rule pack co-authored and signed off with NHAI domain experts, plus assisted ingestion of new MoRTH/NHAI policy circulars into rule-pack PRs for human approval.
4. Schedule-of-Rates (SOR) item code and unit-rate outlier benchmarking (`BQ-006`).
5. Resubmission diffing (tracking resolved, persistent, and newly introduced observations across DPR revisions) and entity-level grouping across 3+ sources.
6. Per-rule precision dashboards driven by stored officer Accept/Reject feedback.
7. Optional fine-tuned on-premises local LLM models for complex narrative-chapter extraction under strict grounding checks.

## 6. Setup and Run

See [README.md](../README.md) for prerequisites, `make setup` / `make demo` / `make test` / `make test-extract` / `make bench`, Windows PowerShell equivalents (`scripts/tasks.ps1`), enabling `LLM_MODE=local`, and adding new rules to `rules/nhai_dpr_v0_1.yaml`.

## 7. Data Handling Statement

Sample DPR material provided for the NHAI Innovation Hackathon 8.0 was stored solely on the local development workstation under `./data/`, strictly excluded from version control via `.gitignore`, never shared or published, and never uploaded to any third-party service. **All ingestion, extraction, validation, UI, and benchmark runs on sample DPR data executed exclusively with `LLM_MODE=none` (100% offline, deterministic, telemetry disabled).**
