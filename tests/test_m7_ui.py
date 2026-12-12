"""M7 Review UI helper & end-to-end officer review persistence tests."""

from __future__ import annotations

import pathlib

import openpyxl
import pymupdf

from dprsentinel.extract import run_extraction
from dprsentinel.ingest import ingest_directory
from dprsentinel.match import run_matching
from dprsentinel.observe import validate_and_generate_findings
from dprsentinel.store.db import CanonicalStore
from dprsentinel.ui.helpers import (
    build_findings_dataframe,
    get_excel_cell_context,
    parse_col_from_cell_ref,
    parse_row_from_cell_ref,
    render_evidence_pdf_png,
)


def test_m7_ui_helpers_and_review_persistence(tmp_path: pathlib.Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    data_dir.mkdir()

    # Create a tiny PDF + XLSX pair with a deliberate BOQ arithmetic error
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Design Ch. 10+000 to Design Ch. 20+000", fontsize=10)
    doc.save(data_dir / "Schedule B.pdf")
    doc.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Abs-1"
    ws.append(["Sr. No.", "Quantity", "Unit", "Reference", "Description of Items", "Rate", "Amount"])
    ws.append([1, 100.0, "Cum", "3.16", "Embankment Construction", 150.0, 25000.0])  # wrong amount!
    wb.save(data_dir / "Cost Estimate.xlsx")
    wb.close()

    with CanonicalStore(out_dir / "dprsentinel.db") as store:
        ingest_directory(data_dir, store, out_dir=out_dir)
        run_extraction(store)
        run_matching(store)
        findings, _ = validate_and_generate_findings(store)

        assert len(findings) >= 1
        df = build_findings_dataframe(findings)
        assert not df.empty
        assert "Severity" in df.columns

        # Test Excel neighborhood context helper
        boq_f = next(f for f in findings if f.rule_id == "BQ-001")
        ev = boq_f.evidence[0]
        r_num = parse_row_from_cell_ref(ev.cell)
        c_num = parse_col_from_cell_ref(ev.cell)
        assert r_num == 2
        assert c_num is not None and c_num >= 1
        ctx = get_excel_cell_context(store, ev.doc_id, ev.sheet or "Abs-1", r_num, target_col=c_num)
        assert not ctx.empty

        # Test PDF page highlight & zoomed crop helpers
        pdf_doc = next(d for d in store.get_documents() if d["ext"] == ".pdf")
        png = render_evidence_pdf_png(store, pdf_doc["doc_id"], 1, [45.0, 35.0, 250.0, 60.0], zoomed=False)
        assert png is not None and png.startswith(b"\x89PNG\r\n\x1a\n")
        png_zoom = render_evidence_pdf_png(store, pdf_doc["doc_id"], 1, [45.0, 35.0, 250.0, 60.0], zoomed=True)
        assert png_zoom is not None and png_zoom.startswith(b"\x89PNG\r\n\x1a\n")

        # Test officer review persistence across reloads
        store.update_review(boq_f.id, "accepted", "Verified with site estimate", "PD NHAI")
        reloaded = store.load_findings()
        r_f = next(f for f in reloaded if f.id == boq_f.id)
        assert r_f.review.status == "accepted"
        assert r_f.review.officer_comment == "Verified with site estimate"
        assert r_f.review.reviewed_by == "PD NHAI"
        assert r_f.review.reviewed_at is not None
