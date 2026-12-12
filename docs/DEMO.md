# DPR-Sentinel — Five-Minute Demo Walk-Through (`docs/DEMO.md`)

## Prerequisites
- Sample DPR files present in `./data/` (gitignored)
- Run `make demo` (Linux/macOS) or `powershell -ExecutionPolicy Bypass -File scripts/tasks.ps1 demo` (Windows)
  - Alternatively, to re-open the UI quickly using an already-ingested DB:
    `python -m dprsentinel demo --skip-ingest`

## Step-by-Step Script (5 Minutes)

1. **Package Overview & Extraction Summary (30 s)**
   - Point out the persistent amber banner: **"Machine-generated — for review by the officer"** and `LLM_MODE=none` (100% offline, zero external data transmission).
   - Highlight KPI cards: **13 documents / 734 pages & sheets**, **492 structure rows**, **253 BOQ items**, **247 alignment curves**, **305 TCS sections**.
   - Briefly click **Extraction Report** tab to show throughput and non-silently-dropped extraction notes (CAD thin mode, `#REF!` cells, low-text pages).

2. **Run Deterministic Validation (20 s)**
   - Click **"Re-run Extraction & Validation"** in the sidebar.
   - Show completion in ~5 seconds with **0 grounding warnings** and **66 findings** graded by severity.

3. **Findings Dashboard by Severity & Category (30 s)**
   - Filter by **Critical** and **Major** findings.
   - Show the **Rule Pack** tab highlighting versioned YAML rules, `verified: false` badges on GD rules, and `needs_expert_input` placeholders where reference thresholds were absent (Hard Rule 2).

4. **Deep-Dive on Two Critical Findings — Side-by-Side Evidence (90 s)**
   - Open **`XD-004` Critical: Major Bridge Span Mismatch at `135+540` (`2x35` vs `2x20`)**:
     - Left panel shows **Schedule B PDF Page 41** rendered with a red bounding box directly highlighting `2x35` (`70 m`).
     - Right panel shows **Cost Estimate Excel Sheet `Bridge`** context rows highlighting `2x20` (`40 m`).
     - Point out delta (`30 m` / `42.9%`), match score (`0.91`), `100% Grounded` badge, and suggested compliance action.
   - Optionally open **`XD-006` Critical: Schedule D Governing IRC Manual Conflict (`IRC:SP:73-2018` vs `IRC:SP:84-2019`)** or **`GD-002` Critical: Service Road Width `285 m` typo on Schedule B Page 7** (highlighting `"Rule awaiting expert verification"`).

5. **Officer Review Actions (30 s)**
   - Enter a brief officer comment on the Major Bridge finding and click **Accept Finding**.
   - Select a Minor finding, add a comment, and click **Save Edited Comment**.
   - Select an Advisory or disputed item and click **Reject (False Positive)** — show instant review status persistence & updated KPI counter.

6. **Export Review Report (20 s)**
   - Click **Download Review Report (.xlsx)** and **Download Findings Schema v1.0 (.json)** in the sidebar.
   - Show that both exports embed officer decisions and the persistent `"Machine-generated — for review by the officer"` banner.

7. **Benchmark & Accuracy Tab (60 s)**
   - Switch to **Accuracy & Benchmark** tab showing real numbers from `make bench` (`docs/accuracy.md`):
     - Separate **Extraction Accuracy** (field-level precision & recall on gold rows)
     - **Fault-Injection Recall** across 6 fault categories (reproducible seed)
     - **False-Positive Audit** on unmodified NH-753B DPR + **Throughput**.

8. **Architecture & Roadmap (40 s)**
   - Summarize deterministic-first pipeline, modular YAML rule packs, offline on-prem readiness, and roadmap (drawing CV, GIS/BIM, circular ingestion proposals, resubmission diffing).
