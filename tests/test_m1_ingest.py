"""M1 Ingestion & Provenance tests (including 20-cell PDF region retrieval acceptance test)."""

from __future__ import annotations

import pathlib
import random

import openpyxl
import pymupdf

from dprsentinel.config import load_profile
from dprsentinel.ingest.pdf_ingest import (
    ingest_pdf,
    render_pdf_page_with_highlight,
    retrieve_pdf_region_text,
)
from dprsentinel.ingest.pipeline import ingest_directory
from dprsentinel.ingest.xlsx_ingest import ingest_xlsx
from dprsentinel.store.db import CanonicalStore


def _make_synthetic_schedule_pdf(path: pathlib.Path, n_rows: int = 12) -> None:
    """Create a 2-page PDF with crisp bordered tables for deterministic provenance tests."""
    doc = pymupdf.open()
    col_x = [50, 100, 210, 340, 440, 540]
    row_h = 26

    for page_idx in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 45), f"Technical Schedule - Page {page_idx + 1} (Design Ch. 116+670 to 172+900)", fontsize=11)
        y0 = 70
        headers = ["Sr.", "Chainage", "Type", "Span", "Width"]
        all_rows = [headers] + [
            [
                str(page_idx * n_rows + r + 1),
                f"{120 + page_idx * 10 + r}+{100 + r * 25:03d}",
                "VUP" if r % 2 == 0 else "LVUP",
                "1 x 20" if r % 2 == 0 else "1 x 12",
                "22.50",
            ]
            for r in range(n_rows)
        ]

        for r_idx, row in enumerate(all_rows):
            ry0 = y0 + r_idx * row_h
            ry1 = ry0 + row_h
            for c_idx, val in enumerate(row):
                rect = pymupdf.Rect(col_x[c_idx], ry0, col_x[c_idx + 1], ry1)
                page.draw_rect(rect, color=(0, 0, 0), width=0.8)
                page.insert_text((col_x[c_idx] + 5, ry0 + 17), val, fontsize=9)

    doc.save(path)
    doc.close()


def _make_synthetic_boq_xlsx(path: pathlib.Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Abs-MCW(RE)"
    ws.append(["Sr. No.", "Quantity", "Unit", "Reference", "Description of Items", "Rate", "Amount"])
    ws.append([1, 100.0, "Cum", "3.16", "Embankment Construction", 150.0, 15000.0])
    ws.append([2, 50.0, "Sqmt", "7.5", "Geogrid Laying", 200.0, 10000.0])
    ws.append([3, 10.0, "Cum", "4.1", "#REF!", "#REF!", "#REF!"])
    wb.save(path)
    wb.close()


def test_m1_pdf_20_random_cells_provenance_retrieval(tmp_path: pathlib.Path) -> None:
    """M1 Acceptance: for 20 random table cells, retrieve the PDF region from provenance."""
    pdf_path = tmp_path / "Schedule B (Synthetic).pdf"
    _make_synthetic_schedule_pdf(pdf_path, n_rows=10)
    profile = load_profile("default")

    doc_rec, elements, _ = ingest_pdf(
        pdf_path,
        doc_id="D01",
        rel_path=pdf_path.name,
        role="schedule_b",
        profile=profile,
    )
    assert doc_rec.page_count == 2
    assert doc_rec.digital_pages == 2
    assert doc_rec.scanned_pages == 0

    table_cells = [e for e in elements if e.element_type == "table_cell" and e.raw_text.strip()]
    assert len(table_cells) >= 40

    rng = random.Random(42)
    sample = rng.sample(table_cells, 20)
    for cell in sample:
        assert cell.doc_id == "D01"
        assert cell.page in (1, 2)
        assert cell.bbox is not None and len(cell.bbox) == 4
        assert cell.method == "pdfplumber_table"

        retrieved = retrieve_pdf_region_text(pdf_path, cell.page, cell.bbox)
        assert cell.raw_text in retrieved or retrieved in cell.raw_text

    # Also verify visual highlight rendering works cleanly
    png_bytes = render_pdf_page_with_highlight(pdf_path, sample[0].page, sample[0].bbox)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png_bytes) > 1000


def test_m1_xlsx_provenance_and_excel_error_surfacing(tmp_path: pathlib.Path) -> None:
    xlsx_path = tmp_path / "Cost Estimate.xlsx"
    _make_synthetic_boq_xlsx(xlsx_path)
    profile = load_profile("default")

    doc_rec, elements, issues = ingest_xlsx(
        xlsx_path,
        doc_id="D02",
        rel_path=xlsx_path.name,
        role="boq",
        profile=profile,
    )
    assert doc_rec.page_count == 1
    assert len(elements) >= 20
    assert any(e.cell_ref == "G2" and e.raw_text == "15000.0" or e.raw_text == "15000" for e in elements)
    assert any(iss.issue_type == "excel_formula_error" for iss in issues)


def test_m1_pipeline_idempotent_and_extraction_report(tmp_path: pathlib.Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    data_dir.mkdir()
    _make_synthetic_schedule_pdf(data_dir / "Schedule B.pdf", n_rows=6)
    _make_synthetic_boq_xlsx(data_dir / "Cost Estimate.xlsx")

    db_path = out_dir / "dprsentinel.db"
    with CanonicalStore(db_path) as store:
        rep1 = ingest_directory(data_dir, store, out_dir=out_dir)
        counts1 = store.table_counts()
        rep2 = ingest_directory(data_dir, store, out_dir=out_dir)
        counts2 = store.table_counts()

    assert rep1["documents_ingested"] == 2
    assert rep1["total_elements"] == rep2["total_elements"]
    assert counts1 == counts2
    assert (out_dir / "extraction_report.json").is_file()


def test_m1_real_sample_20_cells_if_data_present() -> None:
    """If local sample DPR data exists in ./data/unpacked, verify 20 random cells on a real PDF."""
    sample_root = pathlib.Path("data/unpacked")
    if not sample_root.is_dir():
        return
    matches = list(sample_root.rglob("TCS Schedule*.pdf"))
    if not matches:
        return
    pdf_path = matches[0]
    profile = load_profile("default")
    _, elements, _ = ingest_pdf(
        pdf_path,
        doc_id="D99",
        rel_path=pdf_path.name,
        role="tcs_schedule",
        profile=profile,
    )
    table_cells = [e for e in elements if e.element_type == "table_cell" and len(e.raw_text.strip()) >= 3]
    assert len(table_cells) >= 20
    rng = random.Random(7)
    for cell in rng.sample(table_cells, 20):
        assert cell.bbox is not None and cell.page is not None
        retrieved = retrieve_pdf_region_text(pdf_path, cell.page, cell.bbox)
        norm_raw = " ".join(cell.raw_text.split())
        norm_ret = " ".join(retrieved.split())
        assert norm_raw in norm_ret or norm_ret in norm_raw
