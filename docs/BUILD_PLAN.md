# NHAI Hackathon 8.0 — 44-Hour Build Plan

Clock: Sat 12 Dec 14:36 IST to Mon 14 Dec 11:00 IST, about 44 hours. **Target submission: Mon 10:00**, leaving one hour of buffer for portal problems.

## Strategy

Scoring is Innovation 30, Feasibility 30, Scalability and Sustainability 20, Presentation and Documentation 20. Deliverable 2 names the core: **technical schedule validation and cross-document consistency checking**. Win by being narrow, working end to end, evidence-linked and measured, not by covering all five areas shallowly.

Four things judges will remember:
1. Every finding links to document, page, table, extracted value and code clause.
2. Deterministic checks decide pass/fail. The LLM never does.
3. Findings are graded Critical, Major, Minor or Advisory, and the officer reviews every one.
4. A fault-injection benchmark gives real accuracy numbers (recall per fault type, false-positive rate).

## Scope

**In (must work end to end on the sample data)**
- Extract structure rows from technical schedules (chainage, type, span or size, dimensions) and the same facts from DPR report text and tables
- Chainage normalization and integrity checks
- Schedule vs report cross-check, including missing and extra structures
- BOQ arithmetic, duplicate items, and quantity vs schedule counts (if the sample has a BOQ)
- A small curated rule pack of 8 to 12 geometric and cross-section rules, each with its source clause
- Evidence-linked observations, severity grading, officer review UI, export to XLSX and JSON
- Fault-injection benchmark and extraction accuracy check

**Thin (show it, label it as prototype)**
- Drawings and GADs: text layer and title block only, one or two parameters cross-checked if feasible
- Optional LLM help for narrative-text extraction and rewording of observations

**Out (roadmap slide only)**
- Computer vision on drawings, GIS/BIM, full IRC and MoRTH coverage, auto-ingesting circulars, multi-user auth

## Timeline (IST)

| When | Block | Output |
|---|---|---|
| Sat 14:40–16:30 | **Phase 0**: register, read portal rules (formats, size limits, video?), get sample data, inventory it, confirm scope | `docs/data_inventory.md`, scope confirmed |
| Sat 16:30–23:30 | **M1–M3**: ingestion, chainage library, schedule and report extraction | Schedule rows extracted with provenance |
| Sat 23:30–06:30 | Sleep. Optionally leave the agent on M4 only, with tests-must-pass | |
| Sun 06:30–12:30 | **M4–M5**: matcher, rule engine, rules | Findings coming out of the CLI |
| Sun 12:30–19:00 | **M6–M7**: observation generator, severity, review UI with evidence viewer | Demo-able app |
| Sun 19:00 | **Feature freeze** | |
| Sun 20:00–00:00 | **M8**: benchmark, then fix the top false-positive sources | Real accuracy numbers |
| Mon 00:00–03:00 | Finalize concept note and technical documentation with the real numbers | Docs done |
| Mon 03:00–06:30 | Sleep | |
| Mon 06:30–08:30 | Record demo video, test from a clean checkout | Video, tested build |
| Mon 08:30–10:00 | Package and submit | Submitted |
| Mon 10:00–11:00 | Buffer | |

## Decision gates

- **G1, Sat 17:00**: Is the sample data digital PDFs or scans? If mostly scanned, OCR becomes priority one and the rule pack shrinks to 5 rules.
- **G2, Sun 12:00**: Spot-check 30 extracted schedule rows by hand. At least 90% must be correct. If not, stop adding features and fix extraction. Everything downstream depends on it.
- **G3, Sun 19:00**: Feature freeze. After this, only bug fixes, benchmark and docs.
- **G4, Mon 06:30**: Run from a clean checkout with `make demo`. If it fails, nothing else matters until it works.

## Cut order if you fall behind

1. Drawing text extraction
2. LLM rewording of observations (the template text is fine)
3. PDF export (keep XLSX and JSON)
4. UI polish
5. Rules beyond the first 6

**Never cut:** evidence links, severity, "machine-generated, for officer review" labelling, the benchmark, the documentation.

## Five-minute demo script

1. Upload a DPR package. Show the extraction summary: N structures, M BOQ rows, K pages processed (30 s).
2. Run validation (20 s).
3. Findings dashboard by severity and category (30 s).
4. Open one **Critical** finding. Show the side-by-side evidence: PDF page with the value highlighted in both documents, the delta, the clause and the suggested action (90 s).
5. Officer marks it Accepted, edits a comment on another, and rejects one false positive (30 s).
6. Export the review report (20 s).
7. Benchmark slide: "We injected X faults across Y types. Recall was Z, false positives on clean data were W" (60 s).
8. Architecture and roadmap (40 s).

## Risks you need to handle

- **Data restriction.** The notice says sample DPR material "shall not be shared, published or used for any other purpose". Keep your repo private. Gitignore the data folder. Do not put sample pages in public screenshots or a public demo video. Do not send sample content to a third-party LLM API unless you are comfortable that counts as permitted use. The design makes the LLM optional so a fully offline run works.
- **Drive link.** The folder ID in the notice looks truncated. If it does not open, use the link from the registration portal or email the contacts listed (amitmunjal@nhai.org, sharadsingh@nhai.org) now, not tomorrow.
- **Domain correctness.** You are a CSBS student, not a highway engineer. Do not let the tool or the agent invent thresholds. Pull them from the reference material in the sample folder, mark each rule `verified: false` until a domain expert checks it, and say so in the docs. That is a strength (traceability), not a weakness.
- **Overfitting to the sample.** Parsers keyed to one file's layout will look great in your demo and fail if the judges try another DPR. Test on at least two differently formatted documents if the sample has them.

## Submission checklist

- [ ] Registered on the portal
- [ ] Portal format and size limits noted
- [ ] Concept note (PDF)
- [ ] Working prototype plus demo video
- [ ] Sample outputs showing detected discrepancies with references
- [ ] Technical documentation with the real accuracy numbers
- [ ] Source code, private repo or zip, no sample data inside
- [ ] README with run steps, tested on a clean checkout
