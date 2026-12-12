"""Self-contained synthetic DPR showcase package generator (100% non-confidential).

Used automatically in clean cloud/container deployments when `./data/` contains
no local DPR documents (Hard Rule 3: real confidential DPR files are never
committed to Git or uploaded to public hosting). Generates digital PDFs with
real bordered tables (for exact cell-level bounding boxes) and a multi-sheet
Excel Cost Estimate / BOQ workbook so the full deterministic pipeline
(`ingest -> extract -> match -> validate -> ground -> review UI`) runs live.
"""

from __future__ import annotations

import pathlib

import openpyxl
import pymupdf


def _draw_bordered_table(
    page: pymupdf.Page,
    *,
    x0: float,
    y0: float,
    col_widths: list[float],
    rows: list[list[str]],
    row_height: float = 22.0,
    header_height: float = 28.0,
) -> float:
    """Draw a crisp bordered vector table so pdfplumber extracts exact cell bboxes."""
    total_w = sum(col_widths)
    cur_y = y0
    for r_idx, row in enumerate(rows):
        h = header_height if r_idx == 0 else row_height
        if r_idx == 0:
            page.draw_rect(
                pymupdf.Rect(x0, cur_y, x0 + total_w, cur_y + h),
                color=(0.2, 0.25, 0.33),
                fill=(0.93, 0.95, 0.98),
                width=0.8,
            )
        cur_x = x0
        for c_idx, w in enumerate(col_widths):
            rect = pymupdf.Rect(cur_x, cur_y, cur_x + w, cur_y + h)
            page.draw_rect(rect, color=(0.25, 0.3, 0.38), width=0.7)
            txt = row[c_idx] if c_idx < len(row) else ""
            font = "hebo" if r_idx == 0 else "helv"
            fsize = 7.4 if r_idx == 0 else 8.2
            rc = page.insert_textbox(
                pymupdf.Rect(cur_x + 2, cur_y + 3, cur_x + w - 2, cur_y + h - 2),
                txt,
                fontsize=fsize,
                fontname=font,
                color=(0.08, 0.12, 0.20),
                align=pymupdf.TEXT_ALIGN_CENTER,
            )
            if rc < 0:
                page.insert_textbox(
                    pymupdf.Rect(cur_x + 1, cur_y + 2, cur_x + w - 1, cur_y + h - 1),
                    txt,
                    fontsize=6.2,
                    fontname=font,
                    color=(0.08, 0.12, 0.20),
                    align=pymupdf.TEXT_ALIGN_CENTER,
                )
            cur_x += w
        cur_y += h
    return cur_y


def _build_schedule_b_pdf(dest: pathlib.Path) -> None:
    doc = pymupdf.open()

    # Page 1: Corridor Overview, Project Limits, and Service Road (with intentional 285 m width typo)
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text(
        (42, 48),
        "SCHEDULE - B : DEVELOPMENT OF PROJECT HIGHWAY (SYNTHETIC SHOWCASE DPR)",
        fontsize=12,
        fontname="hebo",
        color=(0.06, 0.16, 0.29),
    )
    p1.insert_text(
        (42, 68),
        "Project: 4-Laning of NH-901X Greenfield Demo Corridor from Design Ch. 10+000 to Design Ch. 60+000 (Length 50.000 km)",
        fontsize=9,
        fontname="helv",
    )
    p1.insert_text(
        (42, 86),
        "Design Speed: 100 km/h (Ruling) | Carriageway Width: 2 x 7.0 m (4-Lane Divided) | Governing Manual: IRC:SP:84-2019",
        fontsize=9,
        fontname="helv",
    )
    p1.insert_text((42, 118), "2.3 Service Road / Slip Road Schedule", fontsize=10.5, fontname="hebo")
    _draw_bordered_table(
        p1,
        x0=42,
        y0=128,
        col_widths=[40, 85, 85, 70, 70, 75, 85],
        rows=[
            ["Sr. No.", "From Design\nChainage", "To Design\nChainage", "Length\n(m)", "Side", "Width of\nService Road (m)", "Remarks"],
            ["1", "12+000", "14+500", "2500", "BHS", "7.0", "Built-up section"],
            ["2", "26+000", "28+200", "2200", "LHS", "285.0", "Typo width test"],
            ["3", "44+000", "46+000", "2000", "BHS", "7.5", "Junction approach"],
        ],
    )

    p1.insert_text((42, 275), "2.9 Summary of Proposed Structures", fontsize=10.5, fontname="hebo")
    _draw_bordered_table(
        p1,
        x0=42,
        y0=286,
        col_widths=[50, 260, 100, 100],
        rows=[
            ["Sr. No.", "Type of Structure", "Proposed Nos.", "Remarks"],
            ["1", "Major Bridge", "4", "New construction"],
            ["2", "Minor Bridge", "4", "New construction"],
            ["3", "Vehicular Underpass (VUP)", "4", "Summary mismatch test"],
        ],
    )

    # Page 2: Major Bridges (7.3.1)
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((42, 50), "7.3.1 Major Bridges", fontsize=11.5, fontname="hebo", color=(0.06, 0.16, 0.29))
    p2.insert_text(
        (42, 68),
        "Details of proposed Major Bridges along NH-901X Greenfield Demo Corridor (Design Chainage):",
        fontsize=8.8,
        fontname="helv",
    )
    _draw_bordered_table(
        p2,
        x0=42,
        y0=82,
        col_widths=[40, 90, 115, 78, 82, 105],
        rows=[
            [
                "Sr. No.",
                "Design Chainage\n(Km)",
                "Proposed Span\nArrangement",
                "Total Length\n(m)",
                "Type of\nCrossing",
                "Proposed Width\n(m)",
            ],
            ["1", "10+850", "2 x 30.00", "60.00", "River", "2 x 12.775"],
            ["2", "24+400", "2 x 35.00", "70.00", "River", "2 x 12.775"],
            ["3", "38+120", "3 x 35.00", "105.00", "Canal", "2 x 12.775"],
            ["4", "51+600", "2 x 30.00", "60.00", "Stream", "2 x 12.775"],
        ],
        header_height=34.0,
    )

    # Page 3: Minor Bridges (7.3.2) and VUPs (7.3.5)
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((42, 50), "7.3.2 Minor Bridges", fontsize=11.5, fontname="hebo", color=(0.06, 0.16, 0.29))
    y_end = _draw_bordered_table(
        p3,
        x0=42,
        y0=64,
        col_widths=[40, 90, 115, 78, 82, 105],
        rows=[
            [
                "Sr. No.",
                "Design Chainage\n(Km)",
                "Proposed Span\nArrangement",
                "Total Length\n(m)",
                "Type of\nCrossing",
                "Proposed Width\n(m)",
            ],
            ["1", "15+200", "1 x 15.00", "15.00", "Nalla", "2 x 12.775"],
            ["2", "29+500", "2 x 12.00", "24.00", "Stream", "2 x 12.775"],
            ["3", "42+100", "1 x 18.00", "18.00", "Nalla", "2 x 12.775"],
            ["4", "55+300", "2 x 15.00", "30.00", "Stream", "2 x 12.775"],
        ],
        header_height=34.0,
    )

    p3.insert_text(
        (42, y_end + 32),
        "7.3.5 Vehicular Underpasses (VUP)",
        fontsize=11.5,
        fontname="hebo",
        color=(0.06, 0.16, 0.29),
    )
    _draw_bordered_table(
        p3,
        x0=42,
        y0=y_end + 46,
        col_widths=[40, 90, 115, 78, 82, 105],
        rows=[
            [
                "Sr. No.",
                "Design Chainage\n(Km)",
                "Proposed Span\nArrangement",
                "Vertical\nClearance (m)",
                "Type of\nCrossing",
                "Proposed Width\n(m)",
            ],
            ["1", "18+400", "1 x 20.00", "5.50", "MDR", "2 x 12.775"],
            ["2", "33+750", "1 x 20.00", "5.50", "SH-14", "2 x 12.775"],
            ["3", "48+900", "1 x 20.00", "5.50", "ODR", "2 x 12.775"],
        ],
        header_height=34.0,
    )

    # Page 4: Typical Cross Section Schedule (with deliberate 250 m chainage gap)
    p4 = doc.new_page(width=595, height=842)
    p4.insert_text(
        (42, 50),
        "2.1 Typical Cross Section (TCS) Schedule",
        fontsize=11.5,
        fontname="hebo",
        color=(0.06, 0.16, 0.29),
    )
    _draw_bordered_table(
        p4,
        x0=42,
        y0=66,
        col_widths=[45, 95, 95, 75, 85, 115],
        rows=[
            ["Sr. No.", "From Design\nChainage", "To Design\nChainage", "Length\n(m)", "TCS Type", "Description"],
            ["1", "10+000", "29+750", "19750", "TCS-I", "4-Lane Rural Open"],
            ["2", "30+000", "45+000", "15000", "TCS-II", "4-Lane with Service Road"],
            ["3", "45+000", "60+000", "15000", "TCS-I", "4-Lane Rural Open"],
        ],
    )

    doc.save(str(dest))
    doc.close()


def _build_schedule_d_pdf(dest: pathlib.Path) -> None:
    doc = pymupdf.open()

    p1 = doc.new_page(width=595, height=842)
    p1.insert_text(
        (42, 50),
        "SCHEDULE - D : SPECIFICATIONS AND STANDARDS (SYNTHETIC SHOWCASE DPR)",
        fontsize=12,
        fontname="hebo",
        color=(0.06, 0.16, 0.29),
    )
    p1.insert_text(
        (42, 78),
        "1. General: The Project Highway shall conform to the Manual of Specifications and Standards for Two Laning of",
        fontsize=9.2,
        fontname="helv",
    )
    p1.insert_text(
        (42, 94),
        "Highways with Paved Shoulder published as IRC:SP:73-2018 by the Indian Roads Congress.",
        fontsize=9.2,
        fontname="helv",
    )

    p2 = doc.new_page(width=595, height=842)
    p2.insert_text(
        (42, 50),
        "2. Deviations from the Manual (Four-Lane Standards)",
        fontsize=11,
        fontname="hebo",
        color=(0.06, 0.16, 0.29),
    )
    p2.insert_text(
        (42, 74),
        "Notwithstanding Clause 1 above, all geometric design parameters for this 4-lane project shall follow IRC:SP:84-2019",
        fontsize=9.2,
        fontname="helv",
    )
    p2.insert_text(
        (42, 90),
        "(Manual of Specifications and Standards for Four Laning of Highways) with ruling design speed 100 km/h.",
        fontsize=9.2,
        fontname="helv",
    )

    doc.save(str(dest))
    doc.close()


def _build_cost_estimate_xlsx(dest: pathlib.Path) -> None:
    wb = openpyxl.Workbook()

    # Sheet 1: Bridge (deliberate span mismatches + chainage shift + missing 4th Major Bridge)
    ws_b = wb.active
    ws_b.title = "Bridge"
    ws_b.append(["SYNTHETIC SHOWCASE — NH-901X STRUCTURE ESTIMATE SUMMARY"])
    ws_b.append([])
    ws_b.append(["Sl. No.", "Chainage", "Structure", "Skew", "Proposed structure (No. x Span) (m)", "", "", "Proposal"])
    ws_b.append([1, 10850, "Major Bridge", 0, 2, "x", 30, "New Construction"])
    ws_b.append([2, 24400, "Major Bridge", 15, 2, "x", 20, "New Construction"])  # Mismatch vs 2x35!
    ws_b.append([3, 38120, "Major Bridge", 0, 3, "x", 25, "New Construction"])  # Mismatch vs 3x35!
    ws_b.append([4, 15200, "Minor Bridge", 0, 1, "x", 15, "New Construction"])
    ws_b.append([5, 29518, "Minor Bridge", 0, 2, "x", 12, "New Construction"])  # +18 m shift vs 29+500!
    ws_b.append([6, 42100, "Minor Bridge", 0, 1, "x", 18, "New Construction"])
    ws_b.append([7, 55300, "Minor Bridge", 0, 2, "x", 15, "New Construction"])

    # Sheet 2: Abs-MCW (valid rows + Q*R!=A error + #REF! error + duplicate BOQ row)
    ws_boq = wb.create_sheet("Abs-MCW")
    ws_boq.append(["ABSTRACT OF COST — MAIN CARRIAGEWAY (SYNTHETIC SHOWCASE)"])
    ws_boq.append(["Sr. No.", "Quantity", "Unit", "Reference", "Description of Items", "Rate", "Amount"])
    ws_boq.append([1, 45000.0, "Cum", "3.01", "Clearing and Grubbing Road Land", 125.0, 5625000.0])
    ws_boq.append([2, 185000.0, "Cum", "3.05", "Embankment Construction with Approved Borrow Soil", 340.0, 62900000.0])
    ws_boq.append([3, 62000.0, "Cum", "4.01", "Granular Sub-Base (GSB) Grading-V", 1420.0, 99500000.0])  # Wrong! 88,040,000
    ws_boq.append([4, 48000.0, "Cum", "4.06", "Wet Mix Macadam (WMM) Base Course", 1650.0, "#REF!"])  # Broken formula ref!
    ws_boq.append([5, 22000.0, "Cum", "5.05", "Dense Bituminous Macadam (DBM) Grading-2", 6850.0, 150700000.0])
    ws_boq.append([6, 22000.0, "Cum", "5.05", "Dense Bituminous Macadam (DBM) Grading-2", 6850.0, 150700000.0])  # Duplicate!

    # Sheet 3: TCS (stale total length vs 50,000 m corridor)
    ws_tcs = wb.create_sheet("TCS")
    ws_tcs.append(["TYPICAL CROSS SECTION SCHEDULE (STALE REVISION)"])
    ws_tcs.append(["Sr. No.", "From Chainage", "To Chainage", "Length (m)", "TCS Type"])
    ws_tcs.append([1, "10+000", "28+000", 18000, "TCS-I"])
    ws_tcs.append([2, "28+000", "46+500", 18500, "TCS-II"])

    wb.save(str(dest))


def ensure_synthetic_demo_package(target_dir: pathlib.Path) -> pathlib.Path:
    """Create a 100% synthetic, non-confidential DPR showcase package in `target_dir`."""
    target_dir.mkdir(parents=True, exist_ok=True)
    _build_schedule_b_pdf(target_dir / "Schedule B (Synthetic Showcase).pdf")
    _build_schedule_d_pdf(target_dir / "Schedule D (Synthetic Showcase).pdf")
    _build_cost_estimate_xlsx(target_dir / "Cost Estimate - Road Works (Synthetic Showcase).xlsx")
    return target_dir
