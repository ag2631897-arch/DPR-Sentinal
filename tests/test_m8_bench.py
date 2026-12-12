"""M8 Fault-injection benchmark unit tests on a synthetic clean DB."""

from __future__ import annotations

import json
import pathlib

from dprsentinel.bench import run_benchmark
from dprsentinel.schemas import DocumentRecord
from dprsentinel.store.db import CanonicalStore


def _ev(doc_id: str, doc_name: str, field: str, val: object, page: int | None = 1, sheet: str | None = None, cell: str | None = None) -> str:
    loc = f"Page {page}, Table 1, {val}" if page else f"Sheet '{sheet}', cell {cell}"
    return json.dumps(
        {
            field: {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page": page,
                "sheet": sheet,
                "cell": cell,
                "locator": loc,
                "bbox": [10.0, 20.0, 100.0, 40.0] if page else None,
                "field": field,
                "extracted_value": val,
                "raw_text": str(val),
                "extraction_method": "test_fixture",
                "extraction_confidence": 0.98,
            }
        }
    )


def test_m8_fault_injection_benchmark_on_synthetic_store(tmp_path: pathlib.Path) -> None:
    db_path = tmp_path / "clean.db"
    out_dir = tmp_path / "out"

    with CanonicalStore(db_path) as store:
        for idx, (role, name) in enumerate(
            [
                ("schedule_a", "Schedule A.pdf"),
                ("schedule_b", "Schedule B.pdf"),
                ("schedule_c", "Schedule C.pdf"),
                ("schedule_d", "Schedule D.pdf"),
                ("main_report", "Main Report.pdf"),
                ("boq", "Cost Estimate.xlsx"),
                ("curve_report", "Curve Reports.xlsx"),
            ],
            start=1,
        ):
            store.insert_document(
                DocumentRecord(
                    doc_id=f"D{idx:02d}",
                    doc_name=name,
                    rel_path=name,
                    abs_path=str(tmp_path / name),
                    ext=".xlsx" if name.endswith(".xlsx") else ".pdf",
                    role=role,
                    size_bytes=512,
                    page_count=5,
                    digital_pages=5,
                    scanned_pages=0,
                    sha256=f"h{idx}",
                )
            )

        # Seed 4 clean matched structures, 4 clean BOQ items, 2 vertical & 1 horizontal curves
        structs = []
        for i in range(4):
            ch = 120000.0 + i * 2000.0
            structs.append(
                {
                    "structure_id": f"SB-{i}",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "serial_no": str(i + 1),
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": ch,
                    "chainage_basis": "design",
                    "raw_chainage": f"{int(ch // 1000)}+000",
                    "span_arrangement": "1x20",
                    "total_span_m": 20.0,
                    "vertical_clearance_m": 5.5,
                    "horizontal_clearance_m": 20.0,
                    "drawing_ref": f"GAD-{i}",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", f"VUP-{i}", page=i + 1),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            )
            structs.append(
                {
                    "structure_id": f"BQ-{i}",
                    "doc_id": "D06",
                    "doc_role": "boq",
                    "source_section": "Grade Separator",
                    "serial_no": str(i + 1),
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": ch,
                    "chainage_basis": "design",
                    "raw_chainage": str(int(ch)),
                    "span_arrangement": "1x20",
                    "total_span_m": 20.0,
                    "evidence_json": _ev("D06", "Cost Estimate.xlsx", "chainage", f"BQ-VUP-{i}", page=None, sheet="Grade Separator", cell=f"B{i + 4}"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            )
        store.insert_structures(structs)

        boq_items = []
        for i in range(4):
            qty = 100.0 * (i + 1)
            rate = 250.0
            amt = qty * rate
            boq_items.append(
                {
                    "boq_id": f"BOQ-{i}",
                    "doc_id": "D06",
                    "sheet": "Abs-1",
                    "row_idx": i + 5,
                    "item_kind": "line_item",
                    "item_code": f"3.{10 + i}",
                    "sr_no": str(i + 1),
                    "description": f"Road work earthwork item {i}",
                    "unit": "Cum",
                    "canonical_unit": "cu.m",
                    "quantity": qty,
                    "rate": rate,
                    "amount": amt,
                    "location": "Abs-1",
                    "evidence_json": _ev("D06", "Cost Estimate.xlsx", "amount", amt, page=None, sheet="Abs-1", cell=f"G{i + 5}"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.99,
                }
            )
        store.insert_boq_items(boq_items)

        store.insert_alignment_curves(
            [
                {
                    "curve_id": "VC-1",
                    "doc_id": "D07",
                    "sheet": "VCR",
                    "curve_kind": "vertical",
                    "curve_name": "PVI-1",
                    "station_m": 121000.0,
                    "design_speed_kmph": 100.0,
                    "k_value": 150.0,
                    "profile_curve_type": "Crest",
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "k_value", 150.0, page=None, sheet="VCR", cell="H5"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "curve_id": "HC-1",
                    "doc_id": "D07",
                    "sheet": "REF1",
                    "curve_kind": "horizontal",
                    "curve_name": "Curve.1",
                    "station_m": 122000.0,
                    "radius_m": 500.0,
                    "superelevation_pct": 5.0,
                    "design_speed_kmph": 100.0,
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "superelevation", 5.0, page=None, sheet="REF1", cell="J10"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )

    res = run_benchmark(
        db_path,
        out_dir=out_dir,
        docs_accuracy_path=tmp_path / "accuracy.md",
        seed=42,
        n_per_type=2,
        data_dir=tmp_path,
    )
    assert res["fault_injection_totals"]["injected"] == 12
    assert res["fault_injection_totals"]["detected"] == 12
    assert res["fault_injection_totals"]["overall_recall"] == 1.0
    assert (out_dir / "benchmark_results.json").is_file()
    assert (tmp_path / "accuracy.md").is_file()
