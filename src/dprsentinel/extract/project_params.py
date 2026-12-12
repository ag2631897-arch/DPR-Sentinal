"""Project-level parameter & TCS chainage schedule extractor (M3)."""

from __future__ import annotations

import json
import re
from typing import Any

from dprsentinel.extract.table_utils import (
    make_evidence_dict,
    reconstruct_excel_sheets,
    reconstruct_pdf_tables,
    safe_float,
    union_bbox,
)
from dprsentinel.normalize import parse_chainage, parse_chainage_range
from dprsentinel.store.db import CanonicalStore

_DESIGN_RANGE_RE = re.compile(
    r"Design\s+Ch(?:ainage)?\.?\s*(?:km\s*)?(\d{1,3}\+\d{3}(?:\.\d+)?)\s+to\s+(?:Design\s+)?(?:Ch\.?\s*)?(?:km\s*)?(\d{1,3}\+\d{3}(?:\.\d+)?)",
    re.I,
)
_LENGTH_KM_RE = re.compile(
    r"(?:design\s+length(?:\s+of\s+the\s+proposed\s+highway(?:\s+alignment)?)?|proposed\s+road\s+length|project\s+highway\s+length)[^0-9]{0,25}(\d{1,3}\.\d{2,4})\s*km",
    re.I,
)
_DESIGN_SPEED_RE = re.compile(
    r"design\s+speed\s+(?:of\s+)?(\d{2,3})(?:\s*[-–to]+\s*(\d{2,3}))?\s*km/?p?h",
    re.I,
)
_IRC_MANUAL_RE = re.compile(
    r"(IRC\s*:\s*SP\s*:\s*(?:73|84|87)\s*[-–]\s*\d{4})",
    re.I,
)
_CARRIAGEWAY_WIDTH_RE = re.compile(
    r"paved\s+carriageway\s+shall\s+be\s+(\d+(?:\.\d+)?)\s*(?:m|metre|meter)",
    re.I,
)
_PAVED_SHOULDER_RE = re.compile(
    r"paved\s+shoulders?\s+of\s+(\d+(?:\.\d+)?)\s*m\s+width",
    re.I,
)
_MEDIAN_WIDTH_RE = re.compile(
    r"width\s+of\s+median[^0-9]{0,45}(\d+(?:\.\d+)?)\s*m",
    re.I,
)


def extract_project_params_and_tcs(
    store: CanonicalStore,
    profile: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract project-level parameters and TCS chainage sections across all documents."""
    params: list[dict[str, Any]] = []
    tcs_rows: list[dict[str, Any]] = []
    p_seq = 0
    t_seq = 0

    def _add_param(
        *,
        doc_id: str,
        doc_name: str,
        doc_role: str,
        section: str,
        param_name: str,
        value_num: float | None,
        value_text: str | None,
        unit: str | None,
        raw_text: str,
        page: int | None = None,
        sheet: str | None = None,
        cell: str | None = None,
        locator: str = "",
        bbox: list[float] | None = None,
        method: str = "regex_text_parser",
        confidence: float = 0.94,
    ) -> None:
        nonlocal p_seq
        p_seq += 1
        ev = {
            param_name: make_evidence_dict(
                doc_id=doc_id,
                doc_name=doc_name,
                field_name=param_name,
                extracted_value=value_num if value_num is not None else value_text,
                raw_text=raw_text[:240],
                locator=locator or (f"Page {page}" if page else f"Sheet '{sheet}'"),
                page=page,
                sheet=sheet,
                cell=cell,
                bbox=bbox,
                extraction_method=method,
                extraction_confidence=confidence,
            )
        }
        params.append(
            {
                "param_id": f"PRM-{p_seq:05d}",
                "doc_id": doc_id,
                "doc_role": doc_role,
                "source_section": section,
                "param_name": param_name,
                "value_num": value_num,
                "value_text": value_text,
                "unit": unit,
                "raw_text": raw_text[:240],
                "evidence_json": json.dumps(ev, ensure_ascii=False),
                "extraction_method": method,
                "extraction_confidence": confidence,
            }
        )

    for doc in store.get_documents():
        doc_id = doc["doc_id"]
        doc_name = doc["doc_name"]
        doc_role = doc["role"]

        if doc["ext"] == ".pdf" and doc_role in {
            "schedule_a",
            "schedule_b",
            "schedule_c",
            "schedule_d",
            "tcs_schedule",
            "main_report",
            "other",
        }:
            # 1. Text-block extraction for governing manuals, chainage range, geometric clauses
            seen_doc_range = False
            seen_irc_per_page: set[tuple[int, str]] = set()
            for row in store.conn.execute(
                "SELECT page, locator, bbox_json, raw_text, method, confidence FROM elements WHERE doc_id = ? AND element_type = 'text_block' ORDER BY page, element_id",
                (doc_id,),
            ).fetchall():
                page = int(row["page"])
                txt = " ".join(str(row["raw_text"]).split())
                bbox = json.loads(row["bbox_json"]) if row["bbox_json"] else None
                locator = str(row["locator"])

                if not seen_doc_range:
                    m_rng = _DESIGN_RANGE_RE.search(txt)
                    if m_rng:
                        c1 = parse_chainage(m_rng.group(1), context_basis="design")
                        c2 = parse_chainage(m_rng.group(2), context_basis="design")
                        if c1.ok and c2.ok and c1.meters is not None and c2.meters is not None:
                            seen_doc_range = True
                            _add_param(
                                doc_id=doc_id,
                                doc_name=doc_name,
                                doc_role=doc_role,
                                section=f"Page {page} header",
                                param_name="design_start_chainage_m",
                                value_num=c1.meters,
                                value_text=c1.formatted,
                                unit="m",
                                raw_text=m_rng.group(0),
                                page=page,
                                locator=locator,
                                bbox=bbox,
                            )
                            _add_param(
                                doc_id=doc_id,
                                doc_name=doc_name,
                                doc_role=doc_role,
                                section=f"Page {page} header",
                                param_name="design_end_chainage_m",
                                value_num=c2.meters,
                                value_text=c2.formatted,
                                unit="m",
                                raw_text=m_rng.group(0),
                                page=page,
                                locator=locator,
                                bbox=bbox,
                            )
                            _add_param(
                                doc_id=doc_id,
                                doc_name=doc_name,
                                doc_role=doc_role,
                                section=f"Page {page} header",
                                param_name="design_length_from_header_m",
                                value_num=round(c2.meters - c1.meters, 2),
                                value_text=f"{(c2.meters - c1.meters)/1000.0:.3f} km",
                                unit="m",
                                raw_text=m_rng.group(0),
                                page=page,
                                locator=locator,
                                bbox=bbox,
                            )

                m_len = _LENGTH_KM_RE.search(txt)
                if m_len and page <= 35:
                    km_val = float(m_len.group(1))
                    if 1.0 <= km_val <= 1000.0:
                        _add_param(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            doc_role=doc_role,
                            section=f"Page {page} narrative",
                            param_name="project_length_m",
                            value_num=round(km_val * 1000.0, 2),
                            value_text=f"{km_val} km",
                            unit="m",
                            raw_text=m_len.group(0),
                            page=page,
                            locator=locator,
                            bbox=bbox,
                        )

                m_sp = _DESIGN_SPEED_RE.search(txt)
                if m_sp and page <= 35:
                    sp_val = float(m_sp.group(1))
                    _add_param(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        doc_role=doc_role,
                        section=f"Page {page} clause",
                        param_name="design_speed_kmph",
                        value_num=sp_val,
                        value_text=m_sp.group(0),
                        unit="kmph",
                        raw_text=m_sp.group(0),
                        page=page,
                        locator=locator,
                        bbox=bbox,
                    )

                # Governing IRC manual check (especially Schedule D p1 vs p2!)
                if doc_role in {"schedule_d", "main_report"} and page <= 15:
                    for m_irc in _IRC_MANUAL_RE.finditer(txt):
                        norm_irc = re.sub(r"\s+", "", m_irc.group(1).upper()).replace("–", "-")
                        low_t = txt.lower()
                        if (
                            doc_role == "schedule_d" and page <= 3
                        ) or any(
                            k in low_t for k in ("referred to herein as the manual", "shall conform to", "manual of specifications", "manual of four laning")
                        ):
                            key = (page, norm_irc)
                            if key not in seen_irc_per_page:
                                seen_irc_per_page.add(key)
                                _add_param(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    doc_role=doc_role,
                                    section=f"Page {page} standards",
                                    param_name="governing_irc_manual",
                                    value_num=None,
                                    value_text=norm_irc,
                                    unit=None,
                                    raw_text=txt[:220],
                                    page=page,
                                    locator=locator,
                                    bbox=bbox,
                                )

                if doc_role == "schedule_b" and page <= 10:
                    m_cw = _CARRIAGEWAY_WIDTH_RE.search(txt)
                    if m_cw:
                        is_builtup = "built-up" in txt.lower()
                        _add_param(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            doc_role=doc_role,
                            section=f"Page {page} Clause 1.1",
                            param_name="carriageway_width_builtup_m" if is_builtup else "carriageway_width_open_m",
                            value_num=float(m_cw.group(1)),
                            value_text=f"{m_cw.group(1)} m",
                            unit="m",
                            raw_text=txt[:220],
                            page=page,
                            locator=locator,
                            bbox=bbox,
                        )
                    m_ps = _PAVED_SHOULDER_RE.search(txt)
                    if m_ps:
                        _add_param(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            doc_role=doc_role,
                            section=f"Page {page} Clause 2.5",
                            param_name="paved_shoulder_width_m",
                            value_num=float(m_ps.group(1)),
                            value_text=f"{m_ps.group(1)} m",
                            unit="m",
                            raw_text=txt[:220],
                            page=page,
                            locator=locator,
                            bbox=bbox,
                        )
                    m_med = _MEDIAN_WIDTH_RE.search(txt)
                    if m_med:
                        _add_param(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            doc_role=doc_role,
                            section=f"Page {page} Clause 1.2",
                            param_name="median_width_m",
                            value_num=float(m_med.group(1)),
                            value_text=f"{m_med.group(1)} m",
                            unit="m",
                            raw_text=txt[:220],
                            page=page,
                            locator=locator,
                            bbox=bbox,
                        )

            # 2. PDF tables: TCS schedules, Proposed Lane Configuration, Service Roads, Key Features
            tables = reconstruct_pdf_tables(store, doc)
            for tbl in tables:
                hdr_lows = [h.lower() for h in tbl.headers]
                hdr_joined = " ".join(hdr_lows)

                # A) TCS Schedule tables (e.g., TCS Schedule PDF & Schedule B 2.10)
                if "tcs" in hdr_joined or "typical cross section" in tbl.heading_context.lower():
                    if "chainage" in hdr_joined or any("+" in c.text for r in tbl.rows[:3] for c in r):
                        for row in tbl.rows:
                            texts = [c.text for c in row]
                            joined = " ".join(texts)
                            if re.search(r"^\s*total\b", joined, re.I):
                                continue
                            ch_cells = [c for c in row if parse_chainage(c.text, context_basis="design").format_kind == "plus"]
                            if len(ch_cells) < 2:
                                continue
                            c1 = parse_chainage(ch_cells[0].text, context_basis="design")
                            c2 = parse_chainage(ch_cells[1].text, context_basis="design")
                            if not (c1.ok and c2.ok and c1.meters is not None and c2.meters is not None):
                                continue
                            tcs_cell = next((c for c in row if re.search(r"\bTCS[-\s]*\d", c.text, re.I)), None)
                            if tcs_cell is None:
                                continue
                            # Length column is numeric cell between end chainage and TCS code
                            len_val = None
                            for c in row:
                                if c in (ch_cells[0], ch_cells[1], tcs_cell) or c == row[0]:
                                    continue
                                fv = safe_float(c.text)
                                if fv is not None and "+" not in c.text and "tcs" not in c.text.lower():
                                    len_val = fv * 1000.0 if ("km" in hdr_joined and "length (m)" not in hdr_joined and fv < 50) else fv
                                    break
                            desc_cell = row[-1] if row[-1] != tcs_cell else None
                            ev = {
                                "tcs_row": make_evidence_dict(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    field_name="tcs_section",
                                    extracted_value=f"{c1.formatted}-{c2.formatted} ({tcs_cell.text})",
                                    raw_text=joined[:220],
                                    locator=f"Page {tbl.page}, Table {tbl.table_idx + 1}, row {row[0].row_idx + 1}",
                                    page=tbl.page,
                                    bbox=union_bbox(row),
                                    extraction_method="pdfplumber_tcs_parser",
                                    extraction_confidence=0.96,
                                )
                            }
                            t_seq += 1
                            tcs_rows.append(
                                {
                                    "tcs_id": f"TCS-{t_seq:05d}",
                                    "doc_id": doc_id,
                                    "doc_role": doc_role,
                                    "source_section": f"p{tbl.page} Table {tbl.table_idx + 1}",
                                    "sr_no": row[0].text.strip().rstrip("."),
                                    "start_m": c1.meters,
                                    "end_m": c2.meters,
                                    "stated_length_m": len_val,
                                    "chainage_basis": "design",
                                    "tcs_code": tcs_cell.text.strip(),
                                    "description": desc_cell.text.strip() if desc_cell else "",
                                    "evidence_json": json.dumps(ev, ensure_ascii=False),
                                    "extraction_method": "pdfplumber_tcs_parser",
                                    "extraction_confidence": 0.96,
                                }
                            )
                        continue

                # B) Proposed Lane Configuration table (Main Report Table 6-1 / 6-3) -> project start/end/length
                if ("proposed lane configuration" in hdr_joined or "lane configuration" in hdr_joined) and "design" in hdr_joined:
                    for row in tbl.rows:
                        ch_cells = [c for c in row if parse_chainage(c.text, context_basis="design").format_kind == "plus"]
                        if len(ch_cells) >= 2:
                            c1 = parse_chainage(ch_cells[0].text, context_basis="design")
                            c2 = parse_chainage(ch_cells[1].text, context_basis="design")
                            if c1.ok and c2.ok:
                                _add_param(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    doc_role=doc_role,
                                    section=f"Page {tbl.page} Table {tbl.table_idx + 1}",
                                    param_name="design_start_chainage_m",
                                    value_num=c1.meters,
                                    value_text=c1.formatted,
                                    unit="m",
                                    raw_text=ch_cells[0].text,
                                    page=tbl.page,
                                    locator=ch_cells[0].locator,
                                    bbox=ch_cells[0].bbox,
                                    method="pdfplumber_table",
                                    confidence=0.96,
                                )
                                _add_param(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    doc_role=doc_role,
                                    section=f"Page {tbl.page} Table {tbl.table_idx + 1}",
                                    param_name="design_end_chainage_m",
                                    value_num=c2.meters,
                                    value_text=c2.formatted,
                                    unit="m",
                                    raw_text=ch_cells[1].text,
                                    page=tbl.page,
                                    locator=ch_cells[1].locator,
                                    bbox=ch_cells[1].bbox,
                                    method="pdfplumber_table",
                                    confidence=0.96,
                                )

                # C) Key Features table (Main Report Table 6-2) -> Road Length, Design Speed
                if "features of proposed" in hdr_joined:
                    for row in tbl.rows:
                        row_txt = " ".join(c.text for c in row)
                        low = row_txt.lower()
                        if "road length" in low:
                            val_c = row[-1]
                            fv = safe_float(val_c.text)
                            if fv is not None:
                                _add_param(
                                    doc_id=doc_id,
                                    doc_name=doc_name,
                                    doc_role=doc_role,
                                    section=f"Page {tbl.page} Key Features",
                                    param_name="project_length_m",
                                    value_num=round(fv * 1000.0, 2) if fv < 1000 else fv,
                                    value_text=val_c.text,
                                    unit="m",
                                    raw_text=row_txt,
                                    page=tbl.page,
                                    locator=val_c.locator,
                                    bbox=val_c.bbox,
                                    method="pdfplumber_table",
                                    confidence=0.97,
                                )

                # D) Service Road / Slip Road width table (Schedule B 2.8.2 -> catches width=285 anomaly!)
                latest_ctx = tbl.heading_context.split("|")[-1].strip().lower() if tbl.heading_context else ""
                if (
                    ("width" in hdr_joined or "paved" in hdr_joined or "shyness" in hdr_joined)
                    and ("service road" in latest_ctx or "slip road" in latest_ctx or "2.8." in latest_ctx or "paved carriageway width" in hdr_joined)
                    and "separator" not in latest_ctx
                    and "barrier" not in latest_ctx
                    and "design chainage" in hdr_joined
                ):
                    w_ci = next((i for i, h in enumerate(hdr_lows) if "width" in h or "paved" in h or "shyness" in h), None)
                    if w_ci is None:
                        rhs_ci = next((i for i, h in enumerate(hdr_lows) if "rhs" in h), None)
                        if rhs_ci is not None:
                            w_ci = rhs_ci + 1
                    if w_ci is not None:
                        for row in tbl.rows:
                            if w_ci < len(row):
                                w_cell = row[w_ci]
                                w_val = safe_float(w_cell.text)
                                if w_val is not None:
                                    _add_param(
                                        doc_id=doc_id,
                                        doc_name=doc_name,
                                        doc_role=doc_role,
                                        section=f"Page {tbl.page} Service Road Table",
                                        param_name="service_road_width_m",
                                        value_num=w_val,
                                        value_text=w_cell.text,
                                        unit="m",
                                        raw_text=" | ".join(c.text for c in row if c.text),
                                        page=tbl.page,
                                        locator=w_cell.locator,
                                        bbox=w_cell.bbox,
                                        method="pdfplumber_table",
                                        confidence=0.96,
                                    )

        # 3. Excel BOQ TCS Schedule sheet (detect stale / mismatched TCS schedule in BOQ!)
        if doc["ext"] == ".xlsx" and doc_role == "boq":
            sheets = reconstruct_excel_sheets(store, doc)
            for sname, rows_map in sheets.items():
                if sname.strip().lower() != "tcs schedule":
                    continue
                for r_idx in sorted(rows_map.keys()):
                    if r_idx <= 5:
                        continue
                    cols = rows_map[r_idx]
                    c_from = cols.get(2)
                    c_to = cols.get(3)
                    c_len = cols.get(4)
                    c_tcs = cols.get(5)
                    c_desc = cols.get(6)
                    if not (c_from and c_to and c_tcs):
                        continue
                    p1 = parse_chainage(c_from.text, context_basis="design", default_unit="m")
                    p2 = parse_chainage(c_to.text, context_basis="design", default_unit="m")
                    if not (p1.ok and p2.ok):
                        continue
                    ev = {
                        "tcs_row": make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name="tcs_section",
                            extracted_value=f"{p1.formatted}-{p2.formatted} ({c_tcs.text})",
                            raw_text=f"{c_from.text}..{c_to.text} | {c_tcs.text} | {c_desc.text if c_desc else ''}"[:220],
                            locator=c_from.locator,
                            sheet=sname,
                            cell=c_from.cell_ref,
                            extraction_method="openpyxl_tcs_parser",
                            extraction_confidence=0.96,
                        )
                    }
                    t_seq += 1
                    tcs_rows.append(
                        {
                            "tcs_id": f"TCS-{t_seq:05d}",
                            "doc_id": doc_id,
                            "doc_role": "boq",
                            "source_section": f"Sheet '{sname}'",
                            "sr_no": cols[1].text if 1 in cols else None,
                            "start_m": p1.meters,
                            "end_m": p2.meters,
                            "stated_length_m": safe_float(c_len.text) if c_len else None,
                            "chainage_basis": "design",
                            "tcs_code": c_tcs.text,
                            "description": c_desc.text if c_desc else "",
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "openpyxl_tcs_parser",
                            "extraction_confidence": 0.96,
                        }
                    )

    # Also keep parse_chainage_range available (silence unused import if not directly invoked)
    _ = parse_chainage_range

    store.insert_project_params(params)
    store.insert_tcs_sections(tcs_rows)
    return params, tcs_rows
