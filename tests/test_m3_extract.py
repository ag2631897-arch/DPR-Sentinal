"""M3 Extraction accuracy tests against 32-row gold fixture (+ optional real-sample Gate G2 audit)."""

from __future__ import annotations

import json
import pathlib

import openpyxl
import pymupdf
import pytest

from dprsentinel.extract import run_extraction
from dprsentinel.ingest import ingest_directory
from dprsentinel.normalize import format_chainage
from dprsentinel.store.db import CanonicalStore

GOLD_PATH = pathlib.Path(__file__).parent / "gold" / "synthetic_dpr_gold.json"


def _build_gold_package(data_dir: pathlib.Path, gold: dict) -> None:
    """Materialize a synthetic multi-page Schedule B PDF + Cost Estimate XLSX from the gold spec."""
    pdf_path = data_dir / "Schedule B (Synthetic).pdf"
    doc = pymupdf.open()

    # Page 1: Project clauses + VUPs + LVUPs
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((45, 40), "Upgradation to 4-Lane (Design Ch. 10+000 to Design Ch. 55+000)", fontsize=10)
    p1.insert_text((45, 58), "1.1.1 The paved carriageway shall be 18.0 metre for Four Laning.", fontsize=9)
    p1.insert_text((45, 74), "2.2 All geometric features have been designed for a design speed of 100 kmph.", fontsize=9)

    def _draw_table(page: pymupdf.Page, title: str, y_start: float, headers: list[str], rows: list[list[str]], col_x: list[float]) -> float:
        page.insert_text((col_x[0], y_start), title, fontsize=10)
        y0 = y_start + 12
        rh = 22
        for r_idx, row in enumerate([headers] + rows):
            ry0 = y0 + r_idx * rh
            ry1 = ry0 + rh
            for c_idx, val in enumerate(row):
                rect = pymupdf.Rect(col_x[c_idx], ry0, col_x[c_idx + 1], ry1)
                page.draw_rect(rect, color=(0, 0, 0), width=0.8)
                page.insert_text((col_x[c_idx] + 4, ry0 + 15), val, fontsize=8.5)
        return y0 + (len(rows) + 1) * rh + 18

    vups = [s for s in gold["structures"] if s["structure_type"] == "vup"]
    lvups = [s for s in gold["structures"] if s["structure_type"] == "lvup"]
    mnbs = [s for s in gold["structures"] if s["structure_type"] == "minor_bridge"]
    mjbs = [s for s in gold["structures"] if s["structure_type"] == "major_bridge"]
    boxs = [s for s in gold["structures"] if s["structure_type"] == "box_culvert"]

    col_u = [45, 85, 175, 275, 375, 470, 550]
    y = _draw_table(
        p1,
        "2.9.2 Vehicle Underpasses (VUP)",
        100,
        ["Sr. No.", "Design Chainage (Km)", "Span Arrangement (m)", "Width (m)", "Vertical Clearance (m)", "Remarks"],
        [[s["serial_no"], format_chainage(s["chainage_m"]), s["span_arrangement"], str(s["width_m"]), str(s["vertical_clearance_m"]), "New"] for s in vups],
        col_u,
    )
    _draw_table(
        p1,
        "2.9.3 Light Vehicle Underpasses (LVUP)",
        y,
        ["Sr. No.", "Design Chainage (Km)", "Span Arrangement (m)", "Width (m)", "Vertical Clearance (m)", "Remarks"],
        [[s["serial_no"], format_chainage(s["chainage_m"]), s["span_arrangement"], str(s["width_m"]), str(s["vertical_clearance_m"]), "New"] for s in lvups],
        col_u,
    )

    # Page 2: Minor Bridges, Major Bridges, Box Culverts
    p2 = doc.new_page(width=595, height=842)
    y2 = _draw_table(
        p2,
        "7.3.1 Minor Bridges",
        50,
        ["Sr. No.", "Design Chainage (Km)", "Proposed Span Arrangement", "Total Proposed width (m)", "Skew", "Remarks"],
        [[s["serial_no"], format_chainage(s["chainage_m"]), s["span_arrangement"], str(s["width_m"]), "-", "New"] for s in mnbs],
        col_u,
    )
    y2 = _draw_table(
        p2,
        "7.3.2 Major Bridges",
        y2,
        ["Sr. No.", "Design Chainage (Km)", "Proposed Span Arrangement", "Total Proposed width (m)", "Skew", "Remarks"],
        [[s["serial_no"], format_chainage(s["chainage_m"]), s["span_arrangement"], str(s["width_m"]), "-", "New"] for s in mjbs],
        col_u,
    )
    _draw_table(
        p2,
        "7.2.5 Box Culverts",
        y2,
        ["Sr. No.", "Design Chainage (Km)", "Span Arrangement", "Vertical Clearance (m)", "Skew", "Remarks"],
        [[s["serial_no"], format_chainage(s["chainage_m"]), s["span_arrangement"], str(s["vertical_clearance_m"]), "-", "New"] for s in boxs],
        col_u,
    )

    doc.save(pdf_path)
    doc.close()

    # BOQ Excel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Abs-MCW(RE)"
    ws.append(["Sr. No.", "Quantity", "Unit", "Reference", "Description of Items", "Rate", "Amount"])
    unit_display = {"sq.m": "Hectare", "cu.m": "Cum"}
    for idx, item in enumerate(gold["boq_items"], start=1):
        u_str = "Sqmt" if item["item_code"] == "7.5" else unit_display.get(item["canonical_unit"], "Cum")
        ws.append([idx, item["quantity"], u_str, item["item_code"], f"Road work item {item['item_code']}", item["rate"], item["amount"]])
    wb.save(data_dir / "Cost Estimate.xlsx")
    wb.close()


def _prf(tp: int, pred_total: int, gold_total: int) -> tuple[float, float]:
    prec = tp / pred_total if pred_total else 0.0
    rec = tp / gold_total if gold_total else 0.0
    return round(prec, 4), round(rec, 4)


@pytest.mark.extract
def test_m3_gold_32_rows_field_accuracy(tmp_path: pathlib.Path) -> None:
    """M3 Acceptance: evaluate field-level precision & recall on 32 labelled rows (>= 90% required)."""
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    data_dir.mkdir()
    _build_gold_package(data_dir, gold)

    with CanonicalStore(out_dir / "dprsentinel.db") as store:
        ingest_directory(data_dir, store, out_dir=out_dir)
        run_extraction(store)
        ext_structs = store.fetch_all("structures")
        ext_boq = [b for b in store.fetch_all("boq_items") if b["item_kind"] == "line_item"]
        ext_params = store.fetch_all("project_params")

    # 1. Structure field evaluation (20 rows)
    gold_structs = gold["structures"]
    ch_tp = type_tp = span_tp = width_tp = 0
    width_gold_total = sum(1 for g in gold_structs if g["width_m"] is not None)
    width_pred_total = sum(1 for e in ext_structs if e["width_m"] is not None)

    for g in gold_structs:
        matched = [e for e in ext_structs if e["chainage_m"] is not None and abs(e["chainage_m"] - g["chainage_m"]) <= 1.0]
        if matched:
            ch_tp += 1
            m = matched[0]
            if m["structure_type"] == g["structure_type"]:
                type_tp += 1
            if m["span_arrangement"] == g["span_arrangement"]:
                span_tp += 1
            if g["width_m"] is not None and m["width_m"] is not None and abs(m["width_m"] - g["width_m"]) <= 0.1:
                width_tp += 1

    # 2. BOQ field evaluation (8 rows)
    gold_boq = gold["boq_items"]
    boq_tp = 0
    for g in gold_boq:
        matched = [b for b in ext_boq if b["item_code"] == g["item_code"]]
        if matched:
            b = matched[0]
            if (
                abs((b["quantity"] or 0.0) - g["quantity"]) <= 0.01
                and abs((b["rate"] or 0.0) - g["rate"]) <= 0.01
                and abs((b["amount"] or 0.0) - g["amount"]) <= 0.01
            ):
                boq_tp += 1

    # 3. Project params (4 rows)
    param_tp = 0
    for g in gold["project_params"]:
        if any(p["param_name"] == g["param_name"] and p["value_num"] == pytest.approx(g["value_num"], abs=0.1) for p in ext_params):
            param_tp += 1

    ch_p, ch_r = _prf(ch_tp, len(ext_structs), len(gold_structs))
    ty_p, ty_r = _prf(type_tp, len(ext_structs), len(gold_structs))
    sp_p, sp_r = _prf(span_tp, len(ext_structs), len(gold_structs))
    wd_p, wd_r = _prf(width_tp, width_pred_total, width_gold_total)
    bq_p, bq_r = _prf(boq_tp, len(ext_boq), len(gold_boq))

    print("\n=== M3 GOLD EXTRACTION ACCURACY (32 labelled rows) ===")
    print(f"  Chainage:              precision={ch_p:.2%}  recall={ch_r:.2%} ({ch_tp}/{len(gold_structs)})")
    print(f"  Structure type:        precision={ty_p:.2%}  recall={ty_r:.2%} ({type_tp}/{len(gold_structs)})")
    print(f"  Span arrangement:      precision={sp_p:.2%}  recall={sp_r:.2%} ({span_tp}/{len(gold_structs)})")
    print(f"  Width:                 precision={wd_p:.2%}  recall={wd_r:.2%} ({width_tp}/{width_gold_total})")
    print(f"  BOQ qty/rate/amount:   precision={bq_p:.2%}  recall={bq_r:.2%} ({boq_tp}/{len(gold_boq)})")
    print(f"  Project params:        recall={param_tp / len(gold['project_params']):.2%} ({param_tp}/{len(gold['project_params'])})")

    assert ch_p >= 0.90 and ch_r >= 0.90
    assert ty_p >= 0.90 and ty_r >= 0.90
    assert sp_p >= 0.90 and sp_r >= 0.90
    assert wd_p >= 0.90 and wd_r >= 0.90
    assert bq_p >= 0.90 and bq_r >= 0.90
    assert param_tp == len(gold["project_params"])


@pytest.mark.extract
def test_m3_real_sample_gold_gate_g2_if_present() -> None:
    """Gate G2 check against local gitignored 38-row real sample gold set (when ./data & out/dprsentinel.db exist)."""
    local_gold = pathlib.Path("data/gold_nh753b_38rows.json")
    db_path = pathlib.Path("out/dprsentinel.db")
    if not local_gold.is_file() or not db_path.is_file():
        return

    gold = json.loads(local_gold.read_text(encoding="utf-8"))
    with CanonicalStore(db_path) as store:
        sb_structs = [r for r in store.fetch_all("structures") if r["doc_role"] == "schedule_b"]
        boq_rows = [b for b in store.fetch_all("boq_items") if b["item_kind"] == "line_item"]

    ch_tp = ty_tp = sp_tp = wd_tp = 0
    sp_gold = sum(1 for g in gold["structures"] if g["span_arrangement"] is not None)
    wd_gold = sum(1 for g in gold["structures"] if g["width_m"] is not None)
    for g in gold["structures"]:
        hits = [s for s in sb_structs if s["chainage_m"] is not None and abs(s["chainage_m"] - g["chainage_m"]) <= 1.0 and s["structure_type"] == g["structure_type"]]
        if hits:
            ch_tp += 1
            ty_tp += 1
            m = hits[0]
            if g["span_arrangement"] is not None and m["span_arrangement"] == g["span_arrangement"]:
                sp_tp += 1
            if g["width_m"] is not None and m["width_m"] is not None and abs(m["width_m"] - g["width_m"]) <= 0.1:
                wd_tp += 1

    bq_tp = 0
    for g in gold["boq_items"]:
        hits = [b for b in boq_rows if b["sheet"] == g["sheet"] and b["item_code"] == g["item_code"]]
        if hits:
            b = hits[0]
            if (
                abs((b["quantity"] or 0.0) - g["quantity"]) <= 0.05
                and abs((b["rate"] or 0.0) - g["rate"]) <= 0.05
                and abs((b["amount"] or 0.0) - g["amount"]) <= 1.0
            ):
                bq_tp += 1

    print("\n=== REAL SAMPLE GATE G2 SPOT-CHECK (38 hand-verified rows) ===")
    print(f"  Chainage recall:   {ch_tp}/{len(gold['structures'])} ({ch_tp / len(gold['structures']):.2%})")
    print(f"  Type recall:       {ty_tp}/{len(gold['structures'])} ({ty_tp / len(gold['structures']):.2%})")
    print(f"  Span recall:       {sp_tp}/{sp_gold} ({sp_tp / sp_gold:.2%})")
    print(f"  Width recall:      {wd_tp}/{wd_gold} ({wd_tp / wd_gold:.2%})")
    print(f"  BOQ Q/R/A recall:  {bq_tp}/{len(gold['boq_items'])} ({bq_tp / len(gold['boq_items']):.2%})")

    assert ch_tp / len(gold["structures"]) >= 0.90
    assert ty_tp / len(gold["structures"]) >= 0.90
    assert sp_tp / sp_gold >= 0.90
    assert wd_tp / wd_gold >= 0.90
    assert bq_tp / len(gold["boq_items"]) >= 0.90
