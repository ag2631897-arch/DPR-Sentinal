"""Alignment curve & design-speed deviation extractor (M3)."""

from __future__ import annotations

import json
import re
from typing import Any

from dprsentinel.extract.table_utils import (
    CellInfo,
    make_evidence_dict,
    reconstruct_excel_sheets,
    reconstruct_pdf_tables,
    safe_float,
    union_bbox,
)
from dprsentinel.normalize import parse_chainage
from dprsentinel.store.db import CanonicalStore


def _find_col(headers: dict[int, CellInfo], *keywords: str) -> int | None:
    for c_idx, cell in sorted(headers.items()):
        low = " ".join(cell.text.lower().split())
        if any(kw in low for kw in keywords):
            return c_idx
    return None


def extract_alignment_curves(
    store: CanonicalStore,
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract horizontal/vertical curves from Curve Reports and speed-deviation tables from Schedule D."""
    records: list[dict[str, Any]] = []
    seq = 0

    for doc in store.get_documents():
        doc_id = doc["doc_id"]
        doc_name = doc["doc_name"]

        # 1. Curve Reports Excel workbook
        if doc["ext"] == ".xlsx" and doc["role"] == "curve_report":
            sheets = reconstruct_excel_sheets(store, doc)

            # Horizontal Curves (HCR or REF1)
            for sname, rows_map in sheets.items():
                sl = sname.strip().lower()
                if sl in {"hcr", "ref1"}:
                    # Find header row containing Radius and Start Station
                    hdr_r = None
                    col_map: dict[str, int] = {}
                    for r_idx in sorted(rows_map.keys())[:10]:
                        row = rows_map[r_idx]
                        r_c = _find_col(row, "radius")
                        st_c = _find_col(row, "start station")
                        if r_c is not None and st_c is not None:
                            hdr_r = r_idx
                            col_map = {
                                "radius": r_c,
                                "start": st_c,
                                "end": _find_col(row, "end station") or -1,
                                "speed": _find_col(row, "design speed", "speed") or -1,
                                "e": _find_col(row, "super elevation", "formula e%", "e%") or -1,
                                "trans": _find_col(row, "transition") or -1,
                                "name": _find_col(row, "curve number", "sr. no") or -1,
                            }
                            break
                    if hdr_r is None:
                        continue

                    for r_idx in sorted(rows_map.keys()):
                        if r_idx <= hdr_r:
                            continue
                        row = rows_map[r_idx]
                        rad_c = row.get(col_map["radius"])
                        if rad_c is None:
                            continue
                        rad_val = safe_float(rad_c.text)
                        if rad_val is None or rad_val <= 0:
                            continue
                        st_c = row.get(col_map["start"])
                        en_c = row.get(col_map["end"]) if col_map["end"] > 0 else None
                        sp_c = row.get(col_map["speed"]) if col_map["speed"] > 0 else None
                        e_c = row.get(col_map["e"]) if col_map["e"] > 0 else None
                        tr_c = row.get(col_map["trans"]) if col_map["trans"] > 0 else None
                        nm_c = row.get(col_map["name"]) if col_map["name"] > 0 else None

                        st_ch = parse_chainage(st_c.text, context_basis="design", default_unit="m") if st_c else None
                        en_ch = parse_chainage(en_c.text, context_basis="design", default_unit="m") if en_c else None

                        ev = {
                            "radius": make_evidence_dict(
                                doc_id=doc_id,
                                doc_name=doc_name,
                                field_name="horizontal_radius_m",
                                extracted_value=rad_val,
                                raw_text=rad_c.text,
                                locator=rad_c.locator,
                                sheet=sname,
                                cell=rad_c.cell_ref,
                                extraction_method="openpyxl_curve_parser",
                                extraction_confidence=0.98,
                            )
                        }
                        if e_c is not None:
                            ev["superelevation"] = make_evidence_dict(
                                doc_id=doc_id,
                                doc_name=doc_name,
                                field_name="superelevation_pct",
                                extracted_value=safe_float(e_c.text),
                                raw_text=e_c.text,
                                locator=e_c.locator,
                                sheet=sname,
                                cell=e_c.cell_ref,
                                extraction_method="openpyxl_curve_parser",
                                extraction_confidence=0.98,
                            )

                        seq += 1
                        records.append(
                            {
                                "curve_id": f"CRV-{seq:05d}",
                                "doc_id": doc_id,
                                "sheet": sname,
                                "curve_kind": "horizontal",
                                "curve_name": nm_c.text if nm_c else f"HC-{seq}",
                                "start_m": st_ch.meters if st_ch and st_ch.ok else None,
                                "end_m": en_ch.meters if en_ch and en_ch.ok else None,
                                "station_m": st_ch.meters if st_ch and st_ch.ok else None,
                                "radius_m": rad_val,
                                "transition_m": safe_float(tr_c.text) if tr_c else None,
                                "superelevation_pct": safe_float(e_c.text) if e_c else None,
                                "design_speed_kmph": safe_float(sp_c.text) if sp_c else None,
                                "grade_in": None,
                                "grade_out": None,
                                "k_value": None,
                                "profile_curve_type": None,
                                "sight_distance_type": None,
                                "stated_length_m": None,
                                "evidence_json": json.dumps(ev, ensure_ascii=False),
                                "extraction_method": "openpyxl_curve_parser",
                                "extraction_confidence": 0.98,
                            }
                        )
                    # Prefer REF1 if present or HCR; avoid duplicating same curves across both
                    if sl == "hcr":
                        break

            # Vertical Curves (VCR)
            for sname, rows_map in sheets.items():
                if sname.strip().lower() != "vcr":
                    continue
                hdr_r = None
                col_map = {}
                for r_idx in sorted(rows_map.keys())[:10]:
                    row = rows_map[r_idx]
                    pvi_c = _find_col(row, "pvi station")
                    k_c = _find_col(row, "k value")
                    if pvi_c is not None and k_c is not None:
                        hdr_r = r_idx
                        col_map = {
                            "pvi": pvi_c,
                            "k": k_c,
                            "gin": _find_col(row, "grade in") or -1,
                            "gout": _find_col(row, "grade out") or -1,
                            "ptype": _find_col(row, "profile curve type") or -1,
                            "speed": _find_col(row, "design speed") or -1,
                            "sd": _find_col(row, "sight distance") or -1,
                            "sr": _find_col(row, "sr. no") or -1,
                        }
                        break
                if hdr_r is None:
                    continue
                for r_idx in sorted(rows_map.keys()):
                    if r_idx <= hdr_r:
                        continue
                    row = rows_map[r_idx]
                    pvi_c = row.get(col_map["pvi"])
                    if pvi_c is None:
                        continue
                    st_ch = parse_chainage(pvi_c.text, context_basis="design", default_unit="m")
                    if not st_ch.ok:
                        continue
                    k_c = row.get(col_map["k"])
                    gin_c = row.get(col_map["gin"]) if col_map["gin"] > 0 else None
                    gout_c = row.get(col_map["gout"]) if col_map["gout"] > 0 else None
                    pt_c = row.get(col_map["ptype"]) if col_map["ptype"] > 0 else None
                    sp_c = row.get(col_map["speed"]) if col_map["speed"] > 0 else None
                    sd_c = row.get(col_map["sd"]) if col_map["sd"] > 0 else None
                    sr_c = row.get(col_map["sr"]) if col_map["sr"] > 0 else None

                    k_val = safe_float(k_c.text) if k_c else None
                    gin_val = safe_float(gin_c.text) if gin_c else None
                    gout_val = safe_float(gout_c.text) if gout_c else None
                    sp_val = safe_float(sp_c.text) if sp_c else None

                    anchor = k_c or pvi_c
                    ev = {
                        "pvi": make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="pvi_station",
                            extracted_value=st_ch.formatted,
                            raw_text=pvi_c.text,
                            locator=pvi_c.locator,
                            sheet=sname,
                            cell=pvi_c.cell_ref,
                            extraction_method="openpyxl_curve_parser",
                            extraction_confidence=0.98,
                        ),
                        "k_value": make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="k_value",
                            extracted_value=k_val,
                            raw_text=anchor.text,
                            locator=anchor.locator,
                            sheet=sname,
                            cell=anchor.cell_ref,
                            extraction_method="openpyxl_curve_parser",
                            extraction_confidence=0.98,
                        ),
                    }
                    if gin_c:
                        ev["grade_in"] = make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="grade_in",
                            extracted_value=gin_val,
                            raw_text=gin_c.text,
                            locator=gin_c.locator,
                            sheet=sname,
                            cell=gin_c.cell_ref,
                            extraction_method="openpyxl_curve_parser",
                            extraction_confidence=0.98,
                        )
                    if gout_c:
                        ev["grade_out"] = make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="grade_out",
                            extracted_value=gout_val,
                            raw_text=gout_c.text,
                            locator=gout_c.locator,
                            sheet=sname,
                            cell=gout_c.cell_ref,
                            extraction_method="openpyxl_curve_parser",
                            extraction_confidence=0.98,
                        )

                    seq += 1
                    records.append(
                        {
                            "curve_id": f"CRV-{seq:05d}",
                            "doc_id": doc_id,
                            "sheet": sname,
                            "curve_kind": "vertical",
                            "curve_name": f"PVI-{sr_c.text}" if sr_c else f"PVI-{seq}",
                            "start_m": st_ch.meters,
                            "end_m": st_ch.meters,
                            "station_m": st_ch.meters,
                            "radius_m": None,
                            "transition_m": None,
                            "superelevation_pct": None,
                            "design_speed_kmph": sp_val,
                            "grade_in": gin_val,
                            "grade_out": gout_val,
                            "k_value": k_val,
                            "profile_curve_type": pt_c.text if pt_c else None,
                            "sight_distance_type": sd_c.text if sd_c else None,
                            "stated_length_m": None,
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "openpyxl_curve_parser",
                            "extraction_confidence": 0.98,
                        }
                    )

        # 2. Schedule D Design-Speed Deviation Table (PDF)
        if doc["ext"] == ".pdf" and doc["role"] == "schedule_d":
            tables = reconstruct_pdf_tables(store, doc)
            for tbl in tables:
                hdr_joined = " ".join(tbl.headers).lower()
                if "speed" not in hdr_joined or "chainage" not in hdr_joined:
                    continue
                for row in tbl.rows:
                    texts = [c.text for c in row]
                    joined = " ".join(texts)
                    if "total" in joined.lower():
                        # Store stated total as a summary speed_deviation_total record
                        tot_val = safe_float(texts[-1]) or next((safe_float(t) for t in reversed(texts) if safe_float(t) is not None), None)
                        if tot_val is not None:
                            seq += 1
                            ev = {
                                "total_length": make_evidence_dict(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    field_name="stated_total_length_m",
                                    extracted_value=tot_val,
                                    raw_text=joined,
                                    locator=f"Page {tbl.page}, Table {tbl.table_idx + 1}",
                                    page=tbl.page,
                                    bbox=union_bbox(row),
                                    extraction_method="pdfplumber_table",
                                    extraction_confidence=0.96,
                                )
                            }
                            records.append(
                                {
                                    "curve_id": f"CRV-{seq:05d}",
                                    "doc_id": doc_id,
                                    "sheet": f"Page {tbl.page}",
                                    "curve_kind": "speed_deviation_total",
                                    "curve_name": "Total Deviation Length",
                                    "start_m": None,
                                    "end_m": None,
                                    "station_m": None,
                                    "radius_m": None,
                                    "transition_m": None,
                                    "superelevation_pct": None,
                                    "design_speed_kmph": None,
                                    "grade_in": None,
                                    "grade_out": None,
                                    "k_value": None,
                                    "profile_curve_type": None,
                                    "sight_distance_type": None,
                                    "stated_length_m": tot_val,
                                    "evidence_json": json.dumps(ev, ensure_ascii=False),
                                    "extraction_method": "pdfplumber_table",
                                    "extraction_confidence": 0.96,
                                }
                            )
                        continue

                    # Parse chainage endpoints + length + speed
                    ch_vals = [parse_chainage(t, context_basis="design") for t in texts]
                    valid_ch = [c for c in ch_vals if c.ok and c.format_kind == "plus"]
                    if len(valid_ch) < 2:
                        continue
                    sp_m = re.search(r"(\d+(?:\.\d+)?)\s*km/?h", joined, re.I)
                    sp_val = float(sp_m.group(1)) if sp_m else None
                    # Length is usually the numeric column after the two chainages
                    len_val = None
                    for t in texts:
                        if "+" not in t and "km" not in t.lower():
                            fv = safe_float(t)
                            if fv is not None and fv > 20:
                                len_val = fv
                    seq += 1
                    ev = {
                        "row": make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="speed_deviation_section",
                            extracted_value=len_val,
                            raw_text=joined,
                            locator=f"Page {tbl.page}, Table {tbl.table_idx + 1}",
                            page=tbl.page,
                            bbox=union_bbox(row),
                            extraction_method="pdfplumber_table",
                            extraction_confidence=0.96,
                        )
                    }
                    records.append(
                        {
                            "curve_id": f"CRV-{seq:05d}",
                            "doc_id": doc_id,
                            "sheet": f"Page {tbl.page}",
                            "curve_kind": "speed_deviation",
                            "curve_name": f"Dev-{texts[0]}",
                            "start_m": valid_ch[0].meters,
                            "end_m": valid_ch[1].meters,
                            "station_m": valid_ch[0].meters,
                            "radius_m": None,
                            "transition_m": None,
                            "superelevation_pct": None,
                            "design_speed_kmph": sp_val,
                            "grade_in": None,
                            "grade_out": None,
                            "k_value": None,
                            "profile_curve_type": None,
                            "sight_distance_type": None,
                            "stated_length_m": len_val,
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "pdfplumber_table",
                            "extraction_confidence": 0.96,
                        }
                    )

    store.insert_alignment_curves(records)
    return records
