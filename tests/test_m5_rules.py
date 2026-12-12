"""M5 Rule Engine tests: at least one positive and one negative test for every active rule across CH, XD, BQ, CP, GD."""

from __future__ import annotations

import json
import pathlib

from dprsentinel.match import run_matching
from dprsentinel.schemas import DocumentRecord
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate import load_rule_pack, run_rule_engine


def _ev(doc_id: str = "D01", doc_name: str = "Schedule B.pdf", field: str = "val", val: object = "x", page: int = 1) -> str:
    return json.dumps(
        {
            field: {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "page": page,
                "locator": f"Page {page}, Table 1",
                "bbox": [10.0, 20.0, 100.0, 40.0],
                "field": field,
                "extracted_value": val,
                "raw_text": str(val),
                "extraction_method": "test_fixture",
                "extraction_confidence": 0.98,
            }
        }
    )


def _seed_base_docs(store: CanonicalStore) -> None:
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
                abs_path=f"/tmp/{name}",
                ext=".xlsx" if name.endswith(".xlsx") else ".pdf",
                role=role,
                size_bytes=1024,
                page_count=10,
                digital_pages=10,
                scanned_pages=0,
                sha256=f"hash{idx}",
            )
        )


def _seed_project_limits(store: CanonicalStore, start_m: float = 100000.0, end_m: float = 150000.0) -> None:
    store.insert_project_params(
        [
            {
                "param_id": "P-START",
                "doc_id": "D02",
                "doc_role": "schedule_b",
                "source_section": "Header",
                "param_name": "design_start_chainage_m",
                "value_num": start_m,
                "value_text": "100+000",
                "unit": "m",
                "raw_text": "100+000",
                "evidence_json": _ev("D02", "Schedule B.pdf", "design_start_chainage_m", "100+000"),
                "extraction_method": "test",
                "extraction_confidence": 0.98,
            },
            {
                "param_id": "P-END",
                "doc_id": "D02",
                "doc_role": "schedule_b",
                "source_section": "Header",
                "param_name": "design_end_chainage_m",
                "value_num": end_m,
                "value_text": "150+000",
                "unit": "m",
                "raw_text": "150+000",
                "evidence_json": _ev("D02", "Schedule B.pdf", "design_end_chainage_m", "150+000"),
                "extraction_method": "test",
                "extraction_confidence": 0.98,
            },
        ]
    )


def _run_only(store: CanonicalStore, rule_id: str) -> list:
    _, viols, _ = run_rule_engine(store, only_rule_ids={rule_id})
    return viols


# --- Rule pack contract check ---


def test_rule_pack_hard_rule_2_inactive_placeholders() -> None:
    pack = load_rule_pack()
    assert pack.version == "0.1.0"
    for rid in ("GD-001", "GD-003", "GD-004", "GD-007", "BQ-006"):
        assert pack.rules[rid].status == "needs_expert_input"
        assert pack.rules[rid].verified is False
    for rid in ("GD-002", "GD-005", "GD-006", "GD-008"):
        assert pack.rules[rid].status == "active"
        assert pack.rules[rid].verified is False
        assert pack.rules[rid].source and pack.rules[rid].clause


# --- CH rules (CH-001..CH-005) ---


def test_ch_001_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        store.insert_structures(
            [
                {
                    "structure_id": "S1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 120000.0,
                    "chainage_basis": "design",
                    "raw_chainage": "120+000",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "120+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "CH-001")) == 0

        store.insert_structures(
            [
                {
                    "structure_id": "S2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": None,
                    "chainage_basis": "design",
                    "raw_chainage": "120+1500",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "120+1500"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "CH-001")) == 1


def test_ch_002_004_005_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        _seed_project_limits(store, 100000.0, 102000.0)
        # Clean contiguous TCS
        store.insert_tcs_sections(
            [
                {
                    "tcs_id": "T1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.10",
                    "sr_no": "1",
                    "start_m": 100000.0,
                    "end_m": 101000.0,
                    "stated_length_m": 1000.0,
                    "chainage_basis": "design",
                    "tcs_code": "TCS-1",
                    "description": "Widening",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "tcs_row", "100+000-101+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "tcs_id": "T2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.10",
                    "sr_no": "2",
                    "start_m": 101000.0,
                    "end_m": 102000.0,
                    "stated_length_m": 1000.0,
                    "chainage_basis": "design",
                    "tcs_code": "TCS-2",
                    "description": "Widening",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "tcs_row", "101+000-102+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        assert len(_run_only(store, "CH-002")) == 0
        assert len(_run_only(store, "CH-004")) == 0
        assert len(_run_only(store, "CH-005")) == 0

        # Inject overlap (CH-002), gap (CH-005), and length mismatch (CH-004)
        store.insert_tcs_sections(
            [
                {
                    "tcs_id": "T3",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.10",
                    "sr_no": "3",
                    "start_m": 101900.0,  # 100m overlap with T2!
                    "end_m": 102400.0,
                    "stated_length_m": 450.0,  # 50m wrong length!
                    "chainage_basis": "design",
                    "tcs_code": "TCS-3",
                    "description": "Bypass",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "tcs_row", "101+900-102+400"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "tcs_id": "T4",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.10",
                    "sr_no": "4",
                    "start_m": 102600.0,  # 200m gap after T3!
                    "end_m": 103000.0,
                    "stated_length_m": 400.0,
                    "chainage_basis": "design",
                    "tcs_code": "TCS-4",
                    "description": "Bypass",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "tcs_row", "102+600-103+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        assert len(_run_only(store, "CH-002")) >= 1
        assert len(_run_only(store, "CH-004")) >= 1
        assert len(_run_only(store, "CH-005")) >= 1


def test_ch_003_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        _seed_project_limits(store, 100000.0, 150000.0)
        store.insert_structures(
            [
                {
                    "structure_id": "S1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 125000.0,
                    "chainage_basis": "design",
                    "raw_chainage": "125+000",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "125+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "CH-003")) == 0

        store.insert_structures(
            [
                {
                    "structure_id": "S2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 165000.0,  # 15km outside project end!
                    "chainage_basis": "design",
                    "raw_chainage": "165+000",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "165+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "CH-003")) == 1


# --- XD rules (XD-001..XD-006) ---


def test_xd_001_002_003_004_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        # Clean matched pair
        store.insert_structures(
            [
                {
                    "structure_id": "SB1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "serial_no": "1",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 130250.0,
                    "chainage_basis": "design",
                    "raw_chainage": "130+250",
                    "span_arrangement": "1x20",
                    "total_span_m": 20.0,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "130+250"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "structure_id": "MR1",
                    "doc_id": "D05",
                    "doc_role": "main_report",
                    "source_section": "6.6",
                    "serial_no": "1",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 130250.0,
                    "chainage_basis": "design",
                    "raw_chainage": "130+250",
                    "span_arrangement": "1x20",
                    "total_span_m": 20.0,
                    "evidence_json": _ev("D05", "Main Report.pdf", "chainage", "130+250"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        run_matching(store)
        for rid in ("XD-001", "XD-002", "XD-003", "XD-004"):
            assert len(_run_only(store, rid)) == 0

        # Add faults: unmatched structure (XD-001), type mismatch (XD-002), chainage shift (XD-003), span mismatch (XD-004)
        store.insert_structures(
            [
                {
                    "structure_id": "SB2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "serial_no": "2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 140000.0,
                    "chainage_basis": "design",
                    "raw_chainage": "140+000",
                    "span_arrangement": "1x20",
                    "total_span_m": 20.0,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "chainage", "140+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "structure_id": "SB3",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.3",
                    "serial_no": "3",
                    "structure_type": "lvup",
                    "structure_family": "underpass",
                    "raw_type": "LVUP",
                    "chainage_m": 145000.0,
                    "chainage_basis": "design",
                    "raw_chainage": "145+000",
                    "span_arrangement": "1x12",
                    "total_span_m": 12.0,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "span_arrangement", "1x12"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "structure_id": "MR3",
                    "doc_id": "D05",
                    "doc_role": "main_report",
                    "source_section": "6.6",
                    "serial_no": "3",
                    "structure_type": "svup",  # type diff (same family -> matches!)
                    "structure_family": "underpass",
                    "raw_type": "SVUP",
                    "chainage_m": 145008.0,  # 8m shift
                    "chainage_basis": "design",
                    "raw_chainage": "145+008",
                    "span_arrangement": "1x10",  # span diff
                    "total_span_m": 10.0,
                    "evidence_json": _ev("D05", "Main Report.pdf", "span_arrangement", "1x10"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        run_matching(store)
        assert len(_run_only(store, "XD-001")) == 1
        assert len(_run_only(store, "XD-002")) == 1
        assert len(_run_only(store, "XD-003")) == 1
        assert len(_run_only(store, "XD-004")) == 1


def test_xd_005_006_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        store.insert_structure_summaries(
            [
                {
                    "summary_id": "SM1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "7.7",
                    "structure_type": "major_bridge",
                    "raw_type": "Major Bridge",
                    "stated_count": 5,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "count", 5),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_project_params(
            [
                {
                    "param_id": "M1",
                    "doc_id": "D04",
                    "doc_role": "schedule_d",
                    "source_section": "p2",
                    "param_name": "governing_irc_manual",
                    "value_num": None,
                    "value_text": "IRC:SP:84-2019",
                    "unit": None,
                    "raw_text": "IRC:SP:84-2019",
                    "evidence_json": _ev("D04", "Schedule D.pdf", "governing_irc_manual", "IRC:SP:84-2019"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "XD-005")) == 0
        assert len(_run_only(store, "XD-006")) == 0

        # Add conflicting summary and conflicting manual
        store.insert_structure_summaries(
            [
                {
                    "summary_id": "SM2",
                    "doc_id": "D05",
                    "doc_role": "main_report",
                    "source_section": "Table 6-8",
                    "structure_type": "major_bridge",
                    "raw_type": "Major Bridge",
                    "stated_count": 6,
                    "evidence_json": _ev("D05", "Main Report.pdf", "count", 6),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_project_params(
            [
                {
                    "param_id": "M2",
                    "doc_id": "D04",
                    "doc_role": "schedule_d",
                    "source_section": "p1",
                    "param_name": "governing_irc_manual",
                    "value_num": None,
                    "value_text": "IRC:SP:73-2018",
                    "unit": None,
                    "raw_text": "IRC:SP:73-2018",
                    "evidence_json": _ev("D04", "Schedule D.pdf", "governing_irc_manual", "IRC:SP:73-2018"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "XD-005")) == 1
        assert len(_run_only(store, "XD-006")) == 1


# --- BQ rules (BQ-001..BQ-005) ---


def test_bq_001_002_003_005_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        store.insert_boq_items(
            [
                {
                    "boq_id": "B1",
                    "doc_id": "D06",
                    "sheet": "Abs-1",
                    "row_idx": 5,
                    "item_kind": "line_item",
                    "item_code": "3.16",
                    "sr_no": "1",
                    "description": "Embankment Construction",
                    "unit": "Cum",
                    "canonical_unit": "cu.m",
                    "quantity": 100.0,
                    "rate": 150.0,
                    "amount": 15000.0,
                    "location": "Abs-1",
                    "evidence_json": _ev("D06", "Cost Estimate.xlsx", "amount", 15000.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.99,
                },
                {
                    "boq_id": "B2",
                    "doc_id": "D06",
                    "sheet": "Abs-1",
                    "row_idx": 10,
                    "item_kind": "subtotal",
                    "description": "Total",
                    "amount": 15000.0,
                    "location": "Abs-1",
                    "evidence_json": _ev("D06", "Cost Estimate.xlsx", "amount", 15000.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.99,
                },
            ]
        )
        for rid in ("BQ-001", "BQ-002", "BQ-003", "BQ-005"):
            assert len(_run_only(store, rid)) == 0

        # Inject arithmetic error, duplicate, subtotal error, and unit inconsistency
        store.insert_boq_items(
            [
                {
                    "boq_id": "B3",
                    "doc_id": "D06",
                    "sheet": "Abs-1",
                    "row_idx": 6,
                    "item_kind": "line_item",
                    "item_code": "3.16",
                    "sr_no": "2",
                    "description": "Embankment Construction",  # duplicate!
                    "unit": "Sqm",
                    "canonical_unit": "sq.m",  # unit mismatch for 3.16!
                    "quantity": 100.0,
                    "rate": 150.0,
                    "amount": 25000.0,  # 10,000 arithmetic error!
                    "location": "Abs-1",
                    "evidence_json": _ev("D06", "Cost Estimate.xlsx", "amount", 25000.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.99,
                }
            ]
        )
        assert len(_run_only(store, "BQ-001")) == 1
        assert len(_run_only(store, "BQ-002")) == 1
        assert len(_run_only(store, "BQ-003")) == 1
        assert len(_run_only(store, "BQ-005")) == 1


def test_bq_004_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        base = {
            "source_section": "s",
            "structure_type": "vup",
            "structure_family": "underpass",
            "raw_type": "VUP",
            "chainage_m": 130000.0,
            "chainage_basis": "design",
            "raw_chainage": "130+000",
            "evidence_json": _ev("D02", "Schedule B.pdf", "row", "130+000"),
            "extraction_method": "test",
            "extraction_confidence": 0.98,
        }
        store.insert_structures(
            [
                {**base, "structure_id": "S1", "doc_id": "D02", "doc_role": "schedule_b"},
                {**base, "structure_id": "B1", "doc_id": "D06", "doc_role": "boq"},
            ]
        )
        assert len(_run_only(store, "BQ-004")) == 0

        store.insert_structures([{**base, "structure_id": "B2", "doc_id": "D06", "doc_role": "boq", "chainage_m": 135000.0}])
        assert len(_run_only(store, "BQ-004")) == 1


# --- CP rules (CP-001..CP-003) ---


def test_cp_001_002_003_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        store.insert_structures(
            [
                {
                    "structure_id": "S1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 130250.0,
                    "chainage_basis": "design",
                    "raw_chainage": "130+250",
                    "span_arrangement": "1x20",
                    "drawing_ref": "GAD-VUP-01",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "row", "130+250"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        assert len(_run_only(store, "CP-001")) == 0
        assert len(_run_only(store, "CP-002")) == 0
        assert len(_run_only(store, "CP-003")) == 0

        # Add missing span + missing drawing_ref, and delete schedule_c
        store.insert_structures(
            [
                {
                    "structure_id": "S2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 131000.0,
                    "chainage_basis": "design",
                    "raw_chainage": "131+000",
                    "span_arrangement": None,
                    "drawing_ref": None,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "row", "131+000"),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.conn.execute("DELETE FROM documents WHERE role = 'schedule_c'")
        store.conn.commit()
        assert len(_run_only(store, "CP-001")) == 1
        assert len(_run_only(store, "CP-002")) == 1
        assert len(_run_only(store, "CP-003")) == 1


# --- Active GD rules (GD-002, GD-005, GD-006, GD-008) ---


def test_gd_002_005_006_008_positive_and_negative(tmp_path: pathlib.Path) -> None:
    with CanonicalStore(tmp_path / "db.sqlite") as store:
        _seed_base_docs(store)
        # Compliant values
        store.insert_project_params(
            [
                {
                    "param_id": "P1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "1.1",
                    "param_name": "carriageway_width_open_m",
                    "value_num": 18.0,
                    "value_text": "18.0 m",
                    "unit": "m",
                    "raw_text": "18.0 m",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "carriageway_width_open_m", 18.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_structures(
            [
                {
                    "structure_id": "U1",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 130250.0,
                    "chainage_basis": "design",
                    "raw_chainage": "130+250",
                    "span_arrangement": "1x20",
                    "vertical_clearance_m": 5.5,
                    "horizontal_clearance_m": 20.0,
                    "evidence_json": _ev("D02", "Schedule B.pdf", "vertical_clearance_m", 5.5),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_alignment_curves(
            [
                {
                    "curve_id": "C1",
                    "doc_id": "D07",
                    "sheet": "REF1",
                    "curve_kind": "horizontal",
                    "curve_name": "Curve.1",
                    "station_m": 120000.0,
                    "radius_m": 400.0,
                    "superelevation_pct": 7.0,
                    "design_speed_kmph": 80.0,
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "superelevation", 7.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "curve_id": "C2",
                    "doc_id": "D07",
                    "sheet": "VCR",
                    "curve_kind": "vertical",
                    "curve_name": "PVI-2",
                    "station_m": 121000.0,
                    "design_speed_kmph": 100.0,
                    "k_value": 135.0,
                    "profile_curve_type": "Crest",
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "k_value", 135.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        for rid in ("GD-002", "GD-005", "GD-006", "GD-008"):
            assert len(_run_only(store, rid)) == 0

        # Violating values
        store.insert_project_params(
            [
                {
                    "param_id": "P2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.8.2",
                    "param_name": "service_road_width_m",
                    "value_num": 285.0,
                    "value_text": "285",
                    "unit": "m",
                    "raw_text": "285",
                    "evidence_json": _ev("D02", "Schedule B.pdf", "service_road_width_m", 285.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_structures(
            [
                {
                    "structure_id": "U2",
                    "doc_id": "D02",
                    "doc_role": "schedule_b",
                    "source_section": "2.9.2",
                    "structure_type": "vup",
                    "structure_family": "underpass",
                    "raw_type": "VUP",
                    "chainage_m": 131300.0,
                    "chainage_basis": "design",
                    "raw_chainage": "131+300",
                    "span_arrangement": "1x18",
                    "vertical_clearance_m": 4.8,  # < 5.5
                    "horizontal_clearance_m": 18.0,  # < 20.0
                    "evidence_json": _ev("D02", "Schedule B.pdf", "vertical_clearance_m", 4.8),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                }
            ]
        )
        store.insert_alignment_curves(
            [
                {
                    "curve_id": "C3",
                    "doc_id": "D07",
                    "sheet": "REF1",
                    "curve_kind": "horizontal",
                    "curve_name": "Curve.2",
                    "station_m": 122000.0,
                    "radius_m": 250.0,
                    "superelevation_pct": 8.5,  # > 7.0%
                    "design_speed_kmph": 80.0,
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "superelevation", 8.5),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
                {
                    "curve_id": "C4",
                    "doc_id": "D07",
                    "sheet": "VCR",
                    "curve_kind": "vertical",
                    "curve_name": "PVI-3",
                    "station_m": 123000.0,
                    "design_speed_kmph": 100.0,
                    "k_value": 90.0,  # < 135.0
                    "profile_curve_type": "Crest",
                    "evidence_json": _ev("D07", "Curve Reports.xlsx", "k_value", 90.0),
                    "extraction_method": "test",
                    "extraction_confidence": 0.98,
                },
            ]
        )
        assert len(_run_only(store, "GD-002")) == 1
        assert len(_run_only(store, "GD-005")) == 2  # both vertical & horizontal violations
        assert len(_run_only(store, "GD-006")) == 1
        assert len(_run_only(store, "GD-008")) == 1
