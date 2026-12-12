# DPR-Sentinel — Concept Note and Technical Documentation (DRAFT)

*Working name. Rename freely. Items in [brackets] must be filled from your real data and benchmark runs. Do not submit with placeholders, and do not invent numbers.*

---

# PART A — CONCEPT NOTE

## 1. Problem

A National Highway DPR spans thousands of pages of reports, drawings, technical schedules, BOQs, cost estimates and survey data. Review is largely manual and sample-based. The quality of observations varies with the reviewer's workload and experience, compliance with IRC Codes, MoRTH Specifications and circulars is checked by hand against an evolving reference body, and arithmetic and consistency errors often surface only at execution.

## 2. Proposed solution

DPR-Sentinel is an **evidence-linked review assistant**. It reads a DPR package, builds a structured, source-traceable model of its contents, runs deterministic validation rules over that model, and produces ranked observations that an officer reviews, accepts, edits or rejects.

It is deliberately not a document chatbot. Its outputs are structured findings. Each states what is inconsistent, shows the exact evidence on both sides (document, page, table, value), cites the requirement relied upon, grades severity, and proposes a compliance action. All findings are marked machine-generated and pending officer review.

## 3. Methodology

1. **Ingest.** PDFs and Excel files are parsed to pages, text blocks and tables, each with page and bounding-box provenance. Scanned pages go through OCR with confidence scores.
2. **Extract.** Deterministic parsers (chainage, units, table readers) extract structure schedules, project parameters and BOQ items. An optional LLM extraction layer fills narrative gaps, writes into a fixed schema, and must return the source span. Low-confidence values are flagged, never trusted silently.
3. **Normalize.** Chainages become metres, units are harmonized, and structure types map to a taxonomy.
4. **Match.** Structures are matched across schedule, report, drawings and BOQ using windowed scoring on chainage, type, dimensions and identifiers, followed by optimal assignment. Unmatched items become findings.
5. **Validate.** A rule engine runs five families: chainage integrity, cross-document consistency, BOQ arithmetic and quantity, completeness, and code compliance from a versioned YAML rule pack where each rule carries its source clause.
6. **Observe.** Findings are generated from templates over structured evidence, with an optional LLM rewording step gated by a **grounding check**: any number or identifier not present in the evidence causes rejection.
7. **Review.** An officer works through findings in a UI with side-by-side evidence, then exports a review report.

## 4. Technology stack

Python 3.11; PyMuPDF and pdfplumber for PDF parsing; Tesseract or PaddleOCR for scanned pages; openpyxl and pandas for Excel; SQLite or DuckDB as the canonical store; rapidfuzz and SciPy for matching; pydantic for schemas; Streamlit for the review interface; optional pluggable LLM layer (none, local or remote), disabled by default.

## 5. Intended application in NHAI workflow

DPR submission → automated pre-scrutiny by DPR-Sentinel → officer reviews prioritized findings (Critical first) → observations issued to the consultant with evidence and suggested compliance actions → resubmission re-checked, with a diff of resolved and new findings. Appraisal Committees keep full authority; the tool shortens the path to the issues that matter and removes the sampling limit for mechanical checks.

## 6. Why this is reliable

- **Evidence-first.** A finding cannot exist without evidence. This is enforced in the schema.
- **Deterministic decisions.** Pass/fail, severity and matching are rule-based and reproducible. The LLM never decides.
- **Grounded text.** Generated wording is checked against evidence.
- **Honest uncertainty.** Low-confidence extractions are surfaced for verification, not hidden.
- **Human in the loop.** Every finding is marked for officer review, and officer decisions are recorded.

## 7. Innovation

- Cross-document **entity matching** of structures across schedule, report, drawings and BOQ, with chainage-aware tolerance.
- **Versioned, clause-linked rule packs** so that updates to codes and circulars are data changes, with an audit trail of which rule version produced which finding.
- **Fault-injection benchmark** that measures recall per error type, rather than anecdotal demos.
- **Review-loop feedback**: officer accept/reject decisions feed per-rule precision tracking, so noisy rules can be found and tuned.

## 8. Scalability and sustainability

- Pipeline is document-parallel and stateless, so large DPRs and batches scale horizontally.
- Rule packs are modular: adding a check is adding a YAML rule plus, when needed, a small validator function.
- Deployable on-premises with the LLM layer off, which suits confidentiality requirements.
- Extensible to GIS/BIM sources and drawing computer vision via the same canonical model and evidence schema.
- Low running cost, because most checks are deterministic and need no model calls.

## 9. Limitations (state these honestly)

[Fill from real results. Expect at least: drawing coverage is limited to text layers; code coverage is limited to the implemented rule pack; rules marked unverified need expert sign-off; extraction accuracy varies with document quality and layout.]

---

# PART B — TECHNICAL DOCUMENTATION

## 1. Solution architecture

See `04_architecture_and_validation_design.md` for the full design and the Mermaid diagram. Components: ingestion, normalization, extraction, canonical store, matcher, validation engine, observation generator, review UI, benchmark harness.

## 2. Validation logic

Summarize the rule families (CH, XD, BQ, CP, GD) and the severity matrix from the design document. Include one worked example, end to end, taken from a real finding: [paste: the source values, the matching score, the rule that fired, the computed delta, the severity and why, and the generated observation].

## 3. Performance and accuracy assessment

Fill from `docs/accuracy.md`, generated by `make bench`. Report separately, because they measure different things:

**3.1 Extraction accuracy** (against a hand-labelled gold sample of [N] rows)

| Field | Precision | Recall | Notes |
|---|---|---|---|
| Chainage | [ ] | [ ] | |
| Structure type | [ ] | [ ] | |
| Span / length / width | [ ] | [ ] | |
| BOQ qty / rate / amount | [ ] | [ ] | |

**3.2 Validation recall by injected fault type** ([N] faults per type)

| Fault type | Injected | Detected | Recall |
|---|---|---|---|
| Chainage shift | [ ] | [ ] | [ ] |
| Dimension change | [ ] | [ ] | [ ] |
| Structure removed from schedule | [ ] | [ ] | [ ] |
| Duplicated BOQ item | [ ] | [ ] | [ ] |
| Arithmetic error | [ ] | [ ] | [ ] |
| Out-of-range parameter | [ ] | [ ] | [ ] |

**3.3 False positives:** findings raised on the unmodified sample: [N]; judged valid on manual review: [N]; false-positive rate: [%]. List the main false-positive causes.

**3.4 Throughput:** [pages per minute on stated hardware].

State plainly that the benchmark tests validation logic on injected faults in extracted data, and extraction accuracy separately on a labelled sample. It is not a claim of performance on arbitrary DPRs.

## 4. Limitations

[Copy and extend from Concept Note section 9. Add known failure modes from the benchmark.]

## 5. Potential for further development

1. Computer vision on GADs and drawings (dimension callouts, chainage on plan and profile sheets)
2. GIS/BIM integration for geometric consistency
3. Broader IRC and MoRTH rule coverage, built with domain experts, with automated ingestion of circulars into rule-pack proposals for human approval
4. Cost-estimate benchmarking against schedule-of-rates
5. Resubmission diffing and committee-level dashboards
6. Per-rule precision tracking from officer feedback to tune or retire noisy rules
7. Fine-tuned local models for on-premises extraction

## 6. Setup and run

[Fill after M9: prerequisites, `make demo`, configuration, how to enable the LLM layer, how to add a rule.]

## 7. Data handling statement

Sample DPR material was used only for this hackathon, stored locally, excluded from version control, and not published or shared. [State whether the LLM layer was used for any sample data, and in which mode.]
