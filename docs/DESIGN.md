# DPR-Sentinel — Architecture and Validation Design (docs/DESIGN.md)

Version 0.1. This is the contract for the build. Schema changes require a version bump.

## 1. Architecture

```mermaid
flowchart LR
  A[DPR package: PDF, XLSX] --> B[Ingest: pages, blocks, tables, OCR fallback]
  B --> C[Extract: schedule, report, BOQ, project params]
  C --> D[Normalize: chainage, units, type taxonomy]
  D --> E[(Canonical store with provenance)]
  E --> F[Matcher: cross-document entity matching]
  F --> G[Rule engine: CH, XD, BQ, CP, GD]
  R[rules/*.yaml versioned rule pack] --> G
  G --> H[Observation generator: severity, action, grounding check]
  H --> I[Review UI: evidence viewer, officer decisions]
  I --> J[Export: XLSX, JSON, report]
  L[(Optional LLM: none/local/remote)] -.extract into schema, reword.-> C
  L -.reword only.-> H
```

Principles: provenance on every value; deterministic decisions; LLM optional and subordinate; nothing dropped silently; humans decide.

## 2. Ingestion and extraction

**Ingestion.** For each PDF page: text blocks with bbox, tables via pdfplumber (and Camelot if needed), page images for the viewer. If a page has no usable text layer, OCR it and keep the OCR confidence per token. Excel: each sheet to cells with sheet, row, column. Every element gets `doc_id`, `page` (or sheet), `bbox` (or cell), `method`.

**Extraction targets.**
- *Structure facts*: structure ID or serial number, type, chainage (from, to, or point), span arrangement, total length, width, vertical and horizontal clearance, skew, foundation type, drawing reference
- *Project facts*: project start and end chainage, project length, design speed, lanes, carriageway and shoulder widths, ROW width, terrain type, crust composition
- *BOQ rows*: item code, description, unit, quantity, rate, amount, location or chainage range, section totals
- *Report facts*: the same structure and project facts as stated in narrative and tables, plus counts ("N minor bridges")

**Method order.** (1) deterministic table and regex parsers using config profiles; (2) optional LLM extraction into a JSON schema with required `source_span`; (3) anything that cannot be tied to a span is discarded. Each extracted value carries `extraction_method` and `extraction_confidence`.

**Normalization.**
- Chainage formats to metres: `Km 12+340`, `12+340`, `12.340`, `12340 m`, `CH 12/340`. Keep `chainage_basis` (design vs existing) when stated. Existing and design chainages must never be compared directly without a recorded conversion.
- Units: harmonize m/mm/cm, sq.m, cu.m, MT. Keep the original string next to the normalized value.
- Structure type taxonomy: major bridge, minor bridge, culvert (pipe, slab, box), VUP, LVUP, SVUP, PUP, CUP, flyover, ROB, RUB, interchange, and others from the data. Map synonyms and abbreviations in config.

## 3. Canonical store (tables)

`documents`, `elements` (provenance), `structures`, `project_params`, `boq_items`, `matches`, `findings`, `reviews`, `rule_runs`. A value is stored as `{value, unit, raw_text, evidence_ref, confidence, method}`.

## 4. Matcher

Goal: link the same physical structure across schedule, report, drawings and BOQ.

1. Within each pair of sources, build candidate pairs where chainage difference is within a window (default 50 m, configurable).
2. Score each candidate: `score = 0.45 * chainage_proximity + 0.25 * type_match + 0.20 * dimension_similarity + 0.10 * id_similarity`. Chainage proximity decays linearly to 0 at the window edge. Type match uses the taxonomy (exact = 1, same family = 0.5). Dimension similarity is the relative difference on span or length. ID similarity uses rapidfuzz on serial or name.
3. Solve one-to-one assignment with `scipy.optimize.linear_sum_assignment` on the cost matrix `1 - score`. Accept matches above `min_score` (default 0.6). Pairs with scores between `min_score` and `ambiguous_score` are marked ambiguous and surfaced for review.
4. Outputs: matched, unmatched-A, unmatched-B, ambiguous. Weights and thresholds live in config. Test them on synthetic cases.

## 5. Rule engine

Each rule has: `id`, `family`, `description`, `base_severity`, `params`, `source`, `clause`, `verified`, `status` (`active`, `needs_expert_input`), and a validator. Rules are loaded from `rules/*.yaml`, and the pack version is stamped on every finding.

### 5.1 Rule catalog

**Chainage integrity (CH)**
- CH-001 Chainage unparseable or ambiguous format
- CH-002 Non-monotonic or overlapping chainage in an ordered schedule
- CH-003 Structure chainage outside project start/end
- CH-004 Sum of section lengths differs from project length beyond tolerance
- CH-005 Unexplained gap between consecutive sections

**Cross-document consistency (XD)**
- XD-001 Structure in one document has no counterpart in another (both directions)
- XD-002 Type mismatch for matched structures
- XD-003 Chainage mismatch for matched structures beyond tolerance
- XD-004 Dimension mismatch (span, length, width, clearance, skew)
- XD-005 Count mismatch (report summary count vs schedule rows)
- XD-006 Project parameter differs between chapters or documents (design speed, lanes, widths, ROW, crust)

**BOQ (BQ)**
- BQ-001 Quantity × rate ≠ amount
- BQ-002 Subtotal or total does not sum
- BQ-003 Duplicate item (same code, description and location)
- BQ-004 BOQ quantity inconsistent with schedule (counts, lengths)
- BQ-005 Unit inconsistent for the same item code
- BQ-006 Item code absent from the reference list (only if a reference list is provided)

**Completeness (CP)**
- CP-001 Mandatory schedule field empty
- CP-002 Expected chapter or annexure missing (from a checklist in config)
- CP-003 Structure has no drawing reference

**Code compliance (GD)**, thresholds only from the rule pack
- GD-001 Minimum horizontal curve radius vs design speed
- GD-002 Carriageway and shoulder widths vs cross-section type
- GD-003 ROW width vs minimum for the facility type
- GD-004 Culvert minimum span or vent
- GD-005 Minimum vertical clearance
- GD-006 Maximum superelevation
- GD-007 Maximum gradient

GD values must be sourced from the reference material provided with the sample data, with `source` and `clause` recorded. Until an expert verifies a rule it stays `verified: false`, and the UI shows "rule awaiting expert verification" on any finding it produces. Do not populate these thresholds from memory.

### 5.2 Tolerances (configurable defaults, put them in config)

- Chainage: |Δ| ≤ 1 m is treated as equal (rounding). 1 m < |Δ| ≤ 10 m is a Minor finding. |Δ| > 10 m is Major. A mismatch that moves a structure outside its section limits is Critical.
- Dimensions: |Δ| ≤ 1% equal. 1% to 5% Minor. Over 5% Major. A structural dimension affecting cost or safety (span, clearance) can be raised by rule.
- Arithmetic: |Δ| ≤ rounding tolerance (0.01 currency unit per row) equal. Otherwise severity by magnitude and total impact.

## 6. Severity matrix

| Severity | Meaning | Typical triggers |
|---|---|---|
| Critical | Could affect approval, safety or scope validity | Code violation on a mandatory parameter, structure present in one document and absent from the other, structure outside project limits, large BOQ total error |
| Major | Material inconsistency needing correction before approval | Dimension or chainage mismatch above tolerance, BOQ qty vs schedule mismatch, duplicated costed BOQ item |
| Minor | Small inconsistency or format issue | Chainage within 1–10 m, rounding beyond tolerance, naming or unit inconsistency |
| Advisory | Needs human verification or optional improvement | Low-confidence extraction, missing optional info, unverified rule triggered |

Severity = `f(rule.base_severity, magnitude, extraction_confidence)`. Low confidence downgrades a finding to Advisory with `needs_verification: true`. It never deletes the finding.

## 7. Findings schema (v1)

```json
{
  "schema_version": "1.0",
  "id": "OBS-000123",
  "rule_id": "XD-004",
  "rule_pack_version": "0.1.0",
  "category": "cross_document_consistency",
  "severity": "Major",
  "title": "Span arrangement differs between technical schedule and DPR report",
  "statement": "Generated only from evidence and requirement fields below.",
  "evidence": [
    {
      "doc_id": "D03",
      "doc_name": "…",
      "page": 112,
      "locator": "Table 4.2, row 17",
      "bbox": [72.0, 410.5, 520.0, 428.0],
      "field": "span_arrangement",
      "extracted_value": "3 x 20.0 m",
      "raw_text": "…",
      "extraction_method": "table_parser",
      "extraction_confidence": 0.94
    },
    { "doc_id": "D07", "page": 45, "field": "span_arrangement", "extracted_value": "2 x 25.0 m", "…": "…" }
  ],
  "requirement": {
    "source": "",
    "clause": "",
    "verified_by_expert": false
  },
  "computed": { "delta": 10.0, "tolerance": 0.2, "unit": "m", "match_score": 0.91 },
  "suggested_action": "Reconcile span arrangement between the schedule and the report; confirm against the GAD.",
  "confidence": 0.9,
  "needs_verification": false,
  "machine_generated": true,
  "review": {
    "status": "pending",
    "officer_comment": "",
    "reviewed_by": "",
    "reviewed_at": null
  }
}
```

Validator rules: `evidence` must have length ≥ 1; each evidence item requires `doc_id`, `page` (or `sheet`/`cell`), `field`, `extracted_value`, `raw_text`, `extraction_method`; `machine_generated` is always true; `review.status` is one of `pending`, `accepted`, `rejected`, `edited`; `requirement.source` and `clause` may be empty for pure consistency findings, but not for GD rules.

## 8. Observation generator and grounding check

1. Render `statement` and `suggested_action` from per-rule templates over the structured fields.
2. If `LLM_MODE != none`, optionally reword for readability.
3. **Grounding check:** extract all numbers, chainages and identifiers from the final text. Each must appear in the evidence values, raw text, requirement or computed fields. If any is missing, reject the reworded text and use the template output.
4. Log which path produced the text (`template` or `llm_reworded`).

## 9. Review UI

- Findings table: severity, rule, title, document pair, status, filters, and search
- Evidence panel: for each evidence item, the PDF page image with the bbox highlighted, side by side for two-sided discrepancies; extracted value, raw text, confidence
- Requirement panel: source, clause, verified flag
- Officer actions: accept, reject, edit comment; stored with timestamp
- Persistent banner: "Machine-generated — for review by the officer"
- Summary: counts by severity and category, extraction report link
- Export: XLSX (one row per finding, evidence columns), JSON (schema above)

## 10. Benchmark design

**Validation recall by fault injection.** Take the canonical store from the unmodified sample. Inject N faults per type into a copy: chainage shift (small and large), dimension change, removed structure in one source, duplicated BOQ row, quantity × rate arithmetic error, out-of-range parameter. Run validation. Recall = injected faults with a matching finding (rule and target entity) / injected. Record the seed for reproducibility.

**False positives.** Run on the unmodified sample. Manually review every finding and label it valid, invalid or unclear. Report the false-positive rate and the top invalid-finding causes.

**Extraction accuracy.** Hand-label a gold sample (≥30 schedule rows, plus a handful of project parameters and BOQ rows). Report field-level precision and recall.

**Throughput.** Pages per minute on stated hardware.

Report these separately, and never merge them into one headline number. Never write a number into documentation that did not come from a run.

## 11. Configuration and extensibility

- `config/profiles/*.yaml`: table layouts, header synonyms, type taxonomy, chainage formats
- `rules/*.yaml`: rule definitions and thresholds, with source, clause and verified flag
- `config/matcher.yaml`: window, weights, thresholds
- `config/tolerances.yaml`: tolerances from section 5.2
- Adding a check: add the YAML rule, then a validator function registered by rule ID, plus one positive and one negative test.
