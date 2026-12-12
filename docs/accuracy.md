# DPR-Sentinel — Performance and Accuracy Assessment

*All figures below come strictly from measured runs (`make bench` and `make test-extract`). Extraction accuracy, fault-injection validation recall, manual false-positive review, and throughput are reported separately and never merged into a single headline metric. This benchmark evaluates validation logic on injected faults in extracted data and extraction accuracy separately on labelled rows; it is not a claim of universal performance on arbitrary unseen DPR formats.*

---

## 1. Extraction Accuracy

**A. Real Sample DPR Spot-Check (Gate G2, 38 hand-verified rows: 30 Schedule B structures + 8 BOQ Abs-MCW(RE) items):**

| Field | Matched / Total | Recall | Notes |
|---|---:|---:|---|
| Chainage | 30 / 30 | 100.0% | Exact match within 1 m |
| Structure type | 30 / 30 | 100.0% | Canonical taxonomy match |
| Span arrangement | 28 / 28 | 100.0% | Canonical span normalization |
| Deck / Roadway width | 28 / 28 | 100.0% | Includes twin-deck `2 x 12.775` parsing |
| BOQ qty / rate / amount | 8 / 8 | 100.0% | Exact Q, R, A from `Abs-MCW(RE)` |

**B. Clean-Checkout Synthetic Gold Suite (`tests/gold/synthetic_dpr_gold.json`, 32 labelled rows via `make test-extract`):**
- Chainage: Precision 100.0%, Recall 100.0% (20/20)
- Structure type: Precision 100.0%, Recall 100.0% (20/20)
- Span arrangement: Precision 100.0%, Recall 100.0% (20/20)
- Width: Precision 100.0%, Recall 100.0% (17/17)
- BOQ qty / rate / amount: Precision 100.0%, Recall 100.0% (8/8)
- Project parameters: Recall 100.0% (4/4)

---

## 2. Validation Recall by Injected Fault Type (Seed `20261212`, N = 5 per type)

| Fault Type | Target Rule(s) | Injected | Detected | Recall |
|---|---|---:|---:|---:|
| Chainage shift (small 5-8 m & large 15-30 m) | `XD-003` | 5 | 5 | 100.0% |
| Dimension change (+25% span perturbation) | `XD-004` | 5 | 5 | 100.0% |
| Structure removed from technical schedule | `XD-001` | 5 | 5 | 100.0% |
| Duplicated BOQ item | `BQ-003` | 5 | 5 | 100.0% |
| BOQ arithmetic error (qty x rate != amount) | `BQ-001` | 5 | 5 | 100.0% |
| Out-of-range code parameter (GD-005/006/008) | `GD-005/006/008` | 5 | 5 | 100.0% |
| **Total across 6 fault categories** | — | **30** | **30** | **100.0%** |

---

## 3. False-Positive Audit on Unmodified Sample DPR

- **Findings raised on unmodified sample:** 66 (`Critical`: 21, `Major`: 17, `Minor`: 27, `Advisory`: 1; 0 grounding warnings)
- **Manual review classification (all 66 findings audited line-by-line against source PDFs/XLSX):**
  - **Valid:** 63 / 66 (95.5%)
  - **Invalid (False Positive):** 2 / 66 (**3.0% false-positive rate**)
  - **Unclear / Advisory:** 1 / 66 (1.5%)
- **Main invalid / false-positive & noise causes identified:**
  1. **Retained existing bridge missing Design Chainage in Schedule B (`OBS-000012`, `OBS-000023`):** One retained existing Minor Bridge (Dhamani Khadi) is listed only under Existing Chainage in Schedule B §7.3.4 while costed under Design Chainage `150+247` in BOQ, causing a 25 vs 26 design-chainage count discrepancy and an unmatched BOQ row.
  2. **Global vs row-level GAD referencing (`OBS-000066`, Advisory):** Schedule B cites GAD drawings globally in Clause 7.1.6 (Annexure-III of Schedule A) rather than repeating drawing IDs on every table row.
  3. **Pairwise finding repetition (valid, non-FP UX observation):** Because 3 source pairs (`Schedule B ↔ Main Report`, `Schedule B ↔ BOQ`, `Main Report ↔ BOQ`) are checked independently, a BOQ-only chainage shift (e.g., FOB `119+630` vs `119+700` or LVUP `164+880` vs `164+900`) raises a finding on each affected pair; grouping findings by physical structure entity is planned for v0.2.

---

## 4. Throughput & Hardware

- **Hardware:** Windows 10 (AMD64), `Intel64 Family 6 Model 186 Stepping 2, GenuineIntel`, 16 logical CPUs, Python 3.11.9
- **Full-package ingestion (PDF text/table bboxes + Excel cells):** 13 documents, 734 pages/sheets, 434328 provenance elements in **90.083 s** (**488.88 pages/min**)
- **Deterministic matching + validation + grounding check runtime:** **0.129 s**
