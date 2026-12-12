# DPR-Sentinel — Domain & Implementation Assumptions

Record every assumption about DPR terminology, field meanings, units, or document layouts here. Never silently guess.

## Phase 0 — NH-753B Sample Package Assumptions
1. **Chainage Basis Separation (`existing` vs `design`):**
   - Existing chainages (e.g., Schedule A, Main Report existing-ROW tables) follow the pre-improvement alignment (`~118+745` to `175+100`, ~56.355 km).
   - Design chainages (e.g., Schedule B, Schedule C, Schedule D, TCS Schedule, Curve Reports, Main Report Ch. 6) follow the proposed alignment (`116+670` to `172+900`, ~56.230 km; Main Report states `172+898` / `56.228 km`).
   - Direct matching and cross-document chainage comparisons are performed **only between records sharing the same `chainage_basis`** (primarily `design` across proposed schedules, Main Report Ch. 6, and BOQ structure sheets). Comparing `existing` vs `design` directly without an explicit chainage-equation mapping is forbidden.
2. **Numeric Bare Chainages in Excel (`117585`, `130250`):**
   - In Excel structure sheets and alignment reports where the column header says `Chainage` / `Design Chainage` / `PVI Station` / `Start Station`, 5-to-6-digit plain numbers (e.g., `117585`, `130250`, `116670`) represent **metres** (`117+585`, `130+250`, `116+670`). When `Chainage (Km)` is specified with a decimal number `< 1000` (e.g., `12.340`), it represents kilometres (`12340 m`). Explicit format rules and confidence flags are recorded by the normalizer.
3. **Structure Type Normalization:**
   - Abbreviations observed (`VUP`, `LVUP`, `SVUP`, `PUP`, `CUP`, `VOP`, `EUP`, `ROB`, `RUB`, `FOB`, `HPC`, `MJB`, `MNB`) map to canonical taxonomy keys in `config/profiles/default.yaml`.
   - `Cattle/ Pedestrian Underpass (PUP)` in Schedule B §2.9.5 and `Pedestrian Underpass` in Main Report Table 6-8 are treated as the same canonical type `pup`.
   - `Canal Syphon` (Schedule B §7.7) is kept as its own canonical type `canal_syphon` rather than silently merged into `box_culvert` or `minor_bridge`.
4. **BOQ Abstract & Recap Sheets:**
   - In multi-sheet road-estimate workbooks, sheets whose headers match standard Abstract (`Quantity`, `Unit`, `Description`, `Rate`, `Amount`) or Recap (`Sr. No.`, `Description`, `Amount`) patterns are parsed as BOQ tables. Sheets with out-of-corridor chainages or unrelated lane configurations are flagged rather than silently dropped.
5. **GD Rule Verification Status:**
   - All thresholds extracted from reference clauses inside `./data/` carry `verified: false` until signed off by a highway domain expert. Rules lacking explicit thresholds in `./data/` remain `status: needs_expert_input` (inactive) per Hard Rule 2.
