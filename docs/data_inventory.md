# Phase 0 — Sample DPR Data Inventory

**Project in sample package:** Upgradation of Existing 2-Lane to 4-Lane of GJ/MH Border – Sagbara – Dediapada – Netrang Section of **NH-753B** on Hybrid Annuity Mode (HAM) in Gujarat (`Design Ch. 116+670` to `172+900`; `Existing Ch. 118+745` to `175+100`).
**Storage:** Local, read-only copies under `./data/` (strictly gitignored; never committed or shared).
**Gate G1 Decision:** **DIGITAL PDFs + STRUCTURED XLSX.** Every core schedule and report PDF has a 100% digital text layer with machine-extractable tables. Full scope (all 5 rule families: `CH`, `XD`, `BQ`, `CP`, `GD`) is confirmed; OCR remains a guarded fallback hook for image-only pages.

---

## 1. Complete File Inventory (15 files across 5 folders)

| # | Relative Path (under `data/unpacked/`) | Type | Size (MB) | Pages / Sheets | Digital vs Scanned | Tables Detected | Supported Hackathon Areas |
|---|---|---|---:|---:|---|---|---|
| 1 | `Technical Schedules (PDF Files)/Schedule A (NH-753B).pdf` | PDF | 0.80 | 19 pages | 19/19 digital (0 scanned) | Yes (`pdfplumber`: 18 tables in 9 sampled pages) | **Schedule** (existing highway inventory, existing ROW, junctions, existing bridges & culverts) |
| 2 | `Technical Schedules (PDF Files)/Schedule B (NH-753B).pdf` | PDF | 1.49 | 61 pages | 61/61 digital (0 scanned) | Yes (`pdfplumber`: 14 tables in 9 sampled pages; full TOC) | **Schedule**, **Reference** (proposed carriageway/median/shoulders, clearances, VUP/LVUP/SVUP/PUP/Flyover, TCS table, culverts, bridges, FOB, summary 7.7) |
| 3 | `Technical Schedules (PDF Files)/Schedule C (NH-753B).pdf` | PDF | 0.52 | 24 pages | 24/24 digital (0 scanned) | Yes (`pdfplumber`: 13 tables in 9 sampled pages; full TOC) | **Schedule** (project facilities: toll plaza, bus shelters, truck lay-byes, lighting, signs, barriers) |
| 4 | `Technical Schedules (PDF Files)/Schedule D (NH-753B).pdf` | PDF | 0.26 | 12 pages | 12/12 digital (0 scanned) | Yes (`pdfplumber`: 4 tables in 8 sampled pages) | **Schedule**, **Reference** (IRC/MoRTH standards, MoRTH circulars, deviations table, design-speed deviation schedule) |
| 5 | `Typical Cross Sections/TCS Schedule NH-753B (02-09-2026).pdf` | PDF | 0.15 | 5 pages | 5/5 digital (0 scanned) | Yes (`pdfplumber`: 5/5 pages, 126 contiguous chainage rows) | **Schedule** (chainage-wise Typical Cross Section schedule, `116+670` to `172+900`) |
| 6 | `Typical Cross Sections/NH 753B TCS -02-09-2026.pdf` | PDF (CAD) | 4.64 | 20 pages | 19/20 digital text layer, 1 low-text page | Skipped grid detection (`pdfminer` syntax error on CAD PDF; vector text layer readable via PyMuPDF) | **Drawings** (thin text-layer & title-block extraction of TCS-1..TCS-12 dimensions) |
| 7 | `Reports/NH 753B Draft DPR (Main Report)-R1.pdf` | PDF | 5.59 | 77 pages | 77/77 digital (0 scanned) | Yes (`pdfplumber`: 7 tables in 9 sampled pages; full TOC) | **Report** (project overview, key features Table 6-2, traffic, ROW, pavement, structure summary Table 6-8, VUP/LVUP/PUP/Flyover/FOB/junction tables) |
| 8 | `Reports/NH 753B Traffic Survey Report.pdf` | PDF | 9.20 | 158 pages | 157/158 digital (1 cover/graphic page) | Yes (`pdfplumber`: 9 tables in 9 sampled pages) | **Report** (traffic volume counts, PCU forecasts, axle load, turning movement) |
| 9 | `Reports/NH 753B - Pavement Design Report.pdf` | PDF | 6.64 | 133 pages | 129/133 digital (4 chart/cover pages) | Yes (`pdfplumber`: 6 tables in 9 sampled pages) | **Report** (pavement crust design, CBR, MSA, flexible/rigid composition) |
| 10 | `PATSC Documents/Cost Estimate - Road works (R4) (15.09.2026).xlsx` | XLSX | 2.43 | 74 sheets | Native structured Excel | Native cells (Abstracts `Abs-*`, Measurements `Mes-*`, `RECAP (HAM)`, `RECAP (EPC)`, `RA`, `Bridge`, `Culvert`, `Grade Separator`, plus legacy/auxiliary sheets) | **BOQ**, **Schedule** (BOQ quantities/rates/amounts, recap totals, structure cost/span tables, rate analysis) |
| 11 | `PATSC Documents/PATSC PPT (NH-753B) Netrang-Sagbara (R02).pptx` | PPTX | 6.80 | 39 slides | Native XML text | Slide tables/text (secondary) | **Report** (executive summary presentation for PATSC appraisal) |
| 12 | `Plan & Profile & Alignment Data/Curve Reports NH-753B.xlsx` | XLSX | 5.77 | 10 sheets | Native structured Excel | Native cells (`HCR `, `HCR Data `, `VCR`, `VCR DATA`, `Widening`, `Terrain`, `K Values`, `Profile Check`, `REF1`, `e%`) | **Schedule**, **Reference** (horizontal radii, transition lengths, superelevation `e%`, vertical grades & K-values, IRC K-value lookup table) |
| 13 | `Plan & Profile & Alignment Data/NH 753B - Plan & Profile.pdf` | PDF (CAD) | 355.75 | 83 pages | Sampled 7/9 digital text layer, 2 graphic pages | Skipped grid detection (355 MB CAD vector drawings; thin text-layer sampling only) | **Drawings** (thin prototype: title block / chainage / structure callout text layer) |
| 14 | `Plan & Profile & Alignment Data/Netrang Road Furniture Drawing.pdf` | PDF (CAD) | 280.37 | 58 pages | Sampled 8/9 digital text layer, 1 graphic page | Skipped grid detection (280 MB CAD vector drawings; thin text-layer sampling only) | **Drawings** (thin prototype: road furniture callout text layer) |
| 15 | `Plan & Profile & Alignment Data/NH-753B Alignment R11.kmz` | KMZ | 0.26 | 569 placemarks | Native KML XML | Coordinates/placemarks (out of core scope; GIS roadmap) | Out of core scope (GIS roadmap) |

---

## 2. Chainage Formats Observed

Both **Existing Chainage** (`~118+745` to `175+100`, length `56.355 km`) and **Design Chainage** (`116+670` to `172+900`, length `56.230 km`, or `172+898` / `56.228 km` in Main Report) appear across the package. Preserving `chainage_basis` (`design` vs `existing` vs `unknown`) is essential.

| Pattern Family | Observed Raw Examples | Where Seen |
|---|---|---|
| Prefixed plus-chainage | `Design Ch. 116+670`, `Ch. 172+900`, `km 116+670`, `CH. 117+445.17`, `Ch 150+250` (including line-wrapped `Ch.\n265+500`) | Schedules A–D, Main Report, Traffic/Pavement Reports, Drawings |
| Bare plus-chainage | `116+670`, `172+898`, `130+250`, `117+445.17`, `162+950` | Schedule A/B/C/D tables, TCS Schedule, Main Report tables |
| Plus-chainage with metre suffix | `116+670.00m`, `117+295.16m`, `119+261.45m` | `Curve Reports NH-753B.xlsx` (`HCR `, `VCR`) |
| Numeric metres (bare integer/float) | `116670`, `117585`, `130250`, `149000`, `117089.59` | `Cost Estimate` (`Bridge`, `Culvert`, `Grade Separator`), `Curve Reports` (`Profile Check`, `REF1`) |
| Slash notation | `Ch. 151/500` | Main Report |
| Decimal km | `Km 56.355`, `Km 2.42`, `Km 1.785` | Main Report, Cost Estimate |
| Suffix / alphanumeric chainage (malformed or special) | `100 A`, `400 A` | `Cost Estimate` (`Summary Str.` legacy sheet) |
| Metre lengths / distances | `990 m`, `350 m`, `625.2m`, `3350 Mtr`, `1050 meter` | Schedules, Reports, Cost Estimate, Drawings |

---

## 3. Structure-Type Names Observed

- **Bridges:** `Major Bridge`, `Minor Bridge`, `Canal Syphon` (listed in Schedule B §7.7)
- **Culverts / Cross-Drainage:** `Box Culvert`, `Pipe Culvert`, `HPC` (Hume Pipe Culvert), `Slab Culvert`, `CD Works`
- **Grade Separators & Underpasses:** `Flyover` (`Fly Over`), `VUP` (`Vehicular Underpass`, `Vehicle Underpass`), `LVUP` (`Light Vehicular Underpass`, `Light Vehicle Underpass`), `SVUP` (`Small Vehicle Underpass`, `Smaller Vehicular Underpass`), `PUP` (`Pedestrian Underpass`, `Cattle/ Pedestrian Underpass`), `CUP`, `VOP` (`Vehicle Overpass`), `EUP` (`Elephant Underpass` — listed in Schedule B §7.7 template as Nil), `ROB` (`Road Over Bridge`), `RUB` (`Road Under Bridge`), `Interchange` (`IC`), `FOB` (`Foot Over Bridge` / `Skywalks`)
- **Roadway / Facilities / Retaining:** `TCS` (`TCS-1` through `TCS-12`), `Bypass` (`Greenfield Bypass`), `Realignment`, `Toll Plaza` (`MLFF`), `Bus Bay` / `Bus Shelter`, `Truck Lay Bye`, `Major Junction`, `Minor Junction` / `Intersection`, `Retaining Wall`, `RE Wall` (`RS Wall`), `Toe Wall`, `Breast Wall`

---

## 4. Candidate Error Classes Detectable on This Package

Preliminary inspection already surfaced concrete, high-value candidate error classes across all five rule families:

1. **Cross-document structure & count inconsistencies (`XD-001`, `XD-003`, `XD-004`, `XD-005`):**
   - Structure summary counts disagree across documents and even within the Main Report itself (e.g., Major Bridges `5` in Schedule B §7.7 & Main Report Table 6-2 vs `6` in Main Report Table 6-8; Minor Bridges `26` vs `30`; PUP `12` in Schedule B §2.9.5 & Table 6-2 vs `11` in Table 6-8; Box Culverts `92` vs `94` vs `95`).
   - Matched grade-separator chainages differ by 5 m across sources (e.g., LVUP #4 at `136+310` in Schedule B §2.9.3 vs `136+305` in Main Report p. 34; VUP #6 at `162+950` in Schedule B §2.9.2 vs `162+945` in Cost Estimate `Grade Separator` sheet).
2. **Project-level parameter & chainage integrity discrepancies (`CH-003`, `CH-004`, `XD-006`):**
   - Project end chainage and design length differ across documents (`116+670` to `172+900` = `56.230 km` in Schedules A–D & TCS Schedule vs `116+670` to `172+898` = `56.228 km` in Main Report Tables 6-1/6-2/6-3).
   - Internal specification conflict in Schedule D (Clause 2(a) on p. 1 cites `IRC:SP:73-2018` for Two-Laning, whereas Annexure-I on p. 2 cites `IRC:SP:84-2019` for Four-Laning).
   - Arithmetic / subtotal and data-entry anomalies in schedules (e.g., Schedule D Annexure-II design-speed deviation lengths sum to `24,756 m` vs stated `24,760 m`; Schedule B §2.8.2 row 6 lists `285` in the paved carriageway width column instead of `5.50 m`).
3. **BOQ arithmetic, Excel formula errors, and stale/out-of-corridor sheets (`BQ-001`, `BQ-002`, `BQ-003`, `BQ-004`, `BQ-005`):**
   - Broken Excel references (`#REF!`) in Cost Estimate sheet `Abs-Toll` (item descriptions, rates, amounts) and `#VALUE!`/`#N/A` in `Curve Reports` sheet `e%`.
   - Quantity × rate vs amount and subtotal checks across Cost Estimate Abstract (`Abs-*`) and `RECAP (HAM)` / `RECAP (EPC)` sheets, plus cross-checking structure counts/spans in Cost Estimate (`Bridge`, `Culvert`, `Grade Separator`) against Schedule B, and detecting stale non-project sheets (`TCS Schedule` describing 4-to-6 laning, legacy structure sheets with out-of-corridor chainages).
4. **Geometric & cross-section code compliance (`GD-002`, `GD-005`, `GD-006`, plus K-value checks):**
   - Cross-checking underpass vertical/horizontal clearances in Schedule B §2.9 against Schedule B §2.6.2 (`IRC:SP:84-2019` Clause 2.10.2), carriageway/shoulder/median widths against Schedule B §§1.1–1.2/2.5 (`IRC:SP:84-2019` & `IRC:119-2015`), and horizontal/vertical alignment curves in `Curve Reports NH-753B.xlsx` against project design speed (`100 km/h` / `80 km/h` restricted zones from Schedule D Annexure-II) and the `K Values` table in the workbook.
