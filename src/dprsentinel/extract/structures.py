"""Structure schedule & structure summary count extractors (M3)."""

from __future__ import annotations

import json
import re
from typing import Any

from dprsentinel.extract.table_utils import (
    CellInfo,
    ReconstructedTable,
    make_evidence_dict,
    reconstruct_excel_sheets,
    reconstruct_pdf_tables,
    safe_float,
    union_bbox,
)
from dprsentinel.normalize import (
    normalize_structure_type,
    parse_chainage,
    parse_span_arrangement,
)
from dprsentinel.store.db import CanonicalStore

_SKIP_TABLE_HDR_KWS = (
    "junction",
    "crossroad",
    "leads to",
    "median opening",
    "land use",
    "tcs no",
    "typical cross",
    "service road",
    "slip road",
    "drain",
    "crash barrier",
    "safety barrier",
    "lighting",
    "traffic sign",
    "road marking",
    "sharp curve",
    "deficiency",
    "bypass",
    "realignment",
    "pcu",
    "survey name",
    "atcc",
    "tehsil",
    "right of way",
    "row",
    "speed",
    "pavement quality",
    "bituminous",
    "railing",
    "utility",
    "bus shelter",
    "truck lay",
    "toll plaza",
    "trees",
    "milestone",
    "hectometer",
    "delineator",
    "attenuator",
    "hazard",
    "open well",
)

_COUNT_NUM_RE = re.compile(r"^\s*0*(\d{1,4})\s*(?:nos?\.?|numbers?)?\b", re.I)
_SKEW_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:°|deg|o)?\b", re.I)
_DRAWING_REF_RE = re.compile(r"\b(?:GAD|DRG|DWG)[-\s./:#A-Za-z0-9]{2,30}\b", re.I)


def _infer_type_from_heading(heading_context: str) -> tuple[str, str, str] | None:
    """Return (canonical_type, family, raw_heading_match) from the latest matching heading."""
    if not heading_context:
        return None
    parts = [p.strip() for p in heading_context.split("|") if p.strip()]
    # Check from most recent heading backwards
    for part in reversed(parts):
        low = part.lower()
        # Ignore generic umbrella headings when looking for specific structure type
        if low in {"7 design of structures", "6.5. design of structures", "7.3 bridges", "7.5 grade separated structures"}:
            continue
        res = normalize_structure_type(part)
        if res.ok and res.canonical_type != "unknown":
            return res.canonical_type, res.family, part
    return None


def _is_summary_count_table(tbl: ReconstructedTable) -> bool:
    hdr_low = " ".join(tbl.headers).lower()
    if "chainage" in hdr_low:
        return False
    if any(k in hdr_low for k in ("total numbers", "new construction", "features of proposed alignment")):
        return True
    if "structure" in hdr_low and "total" in hdr_low:
        return True
    return False


def _extract_summary_counts_from_table(
    tbl: ReconstructedTable,
    seq_start: int,
) -> tuple[list[dict[str, Any]], int]:
    """Extract structure count summaries (e.g., Schedule B 7.7, Main Report Table 6-2 & 6-8)."""
    out: list[dict[str, Any]] = []
    seq = seq_start
    hdr_lows = [h.lower() for h in tbl.headers]

    # Locate name column and count columns
    name_col = None
    total_col = None
    retain_col = widen_col = recon_col = new_col = None

    for idx, h in enumerate(hdr_lows):
        if any(k in h for k in ("name of the structure", "structure", "description")) and name_col is None:
            name_col = idx
        elif any(k in h for k in ("total", "features of proposed")) and total_col is None:
            total_col = idx
        elif "retain" in h:
            retain_col = idx
        elif "widen" in h:
            widen_col = idx
        elif "reconstruct" in h:
            recon_col = idx
        elif "new" in h:
            new_col = idx

    if name_col is None or total_col is None:
        return out, seq

    section_label = tbl.heading_context.split("|")[-1].strip() if tbl.heading_context else f"Page {tbl.page}"

    for row in tbl.rows:
        if name_col >= len(row) or total_col >= len(row):
            continue
        name_cell = row[name_col]
        tot_cell = row[total_col]
        raw_name = name_cell.text.strip()
        if not raw_name or raw_name.lower() in {"total", "grand total", "nil", "-"}:
            continue

        tax = normalize_structure_type(raw_name)
        if not tax.ok or tax.family in {"facility", "unknown"}:
            continue

        m_cnt = _COUNT_NUM_RE.match(tot_cell.text.strip())
        if not m_cnt:
            continue
        stated = int(m_cnt.group(1))

        def _opt_int(ci: int | None, _row: list[CellInfo] = row) -> int | None:
            if ci is None or ci >= len(_row):
                return None
            m = _COUNT_NUM_RE.match(_row[ci].text.strip())
            return int(m.group(1)) if m else None

        ev = {
            "count": make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="structure_count",
                extracted_value=stated,
                raw_text=f"{raw_name}: {tot_cell.text.strip()}",
                locator=tot_cell.locator,
                page=tbl.page,
                bbox=union_bbox([name_cell, tot_cell]),
                extraction_method=tot_cell.method,
                extraction_confidence=tot_cell.confidence,
            )
        }
        seq += 1
        out.append(
            {
                "summary_id": f"SUM-{seq:05d}",
                "doc_id": tbl.doc_id,
                "doc_role": tbl.doc_role,
                "source_section": f"p{tbl.page} {section_label[:80]}",
                "structure_type": tax.canonical_type,
                "raw_type": raw_name,
                "stated_count": stated,
                "retain_count": _opt_int(retain_col),
                "widening_count": _opt_int(widen_col),
                "reconstruction_count": _opt_int(recon_col),
                "new_count": _opt_int(new_col),
                "evidence_json": json.dumps(ev, ensure_ascii=False),
                "extraction_method": "pdfplumber_summary_parser",
                "extraction_confidence": 0.96,
            }
        )
    return out, seq


def _reconstruct_row_span(
    row: list[CellInfo],
    span_cols: list[int],
    exclude_cols: set[int] | None = None,
) -> tuple[str | None, list[CellInfo]]:
    """Combine single or split span columns (e.g., ['4', 'x', '8.0'] -> '4 x 8.0')."""
    if not span_cols:
        return None, []
    cells = [row[i] for i in sorted(set(span_cols)) if i < len(row) and row[i].text.strip()]
    if not cells:
        return None, []
    joined = " ".join(c.text.strip() for c in cells)
    if re.search(r"\d+\s*[xX×*]\s*\d+", joined):
        return joined, cells
    # If two numeric tokens came from split (Nos., Span) columns without an explicit 'x' cell
    if len(cells) == 2 and safe_float(cells[0].text) is not None and safe_float(cells[1].text) is not None:
        return f"{cells[0].text.strip()} x {cells[1].text.strip()}", cells
    # Fallback: scan non-excluded row cells for an explicit N x M span token
    skip = exclude_cols or set()
    for idx, c in enumerate(row):
        if idx in skip:
            continue
        if re.search(r"\b\d+\s*[xX×*]\s*\d+(?:\.\d+)?", c.text):
            return c.text.strip(), [c]
    return joined, cells


def _parse_width_m(raw: str | None) -> float | None:
    """Parse deck/roadway width, handling twin decks such as '2 x 11.1' -> 22.2."""
    if not raw:
        return None
    m_twin = re.search(r"(\d+)\s*[xX×*]\s*(\d+(?:\.\d+)?)", raw)
    if m_twin:
        return round(int(m_twin.group(1)) * float(m_twin.group(2)), 3)
    return safe_float(raw)


def _extract_structures_from_pdf_table(
    tbl: ReconstructedTable,
    seq_start: int,
) -> tuple[list[dict[str, Any]], int]:
    out: list[dict[str, Any]] = []
    seq = seq_start
    if not tbl.rows:
        return out, seq

    hdr_lows = [h.lower() for h in tbl.headers]
    hdr_joined = " ".join(hdr_lows)

    if "chainage" not in hdr_joined and "ch." not in hdr_joined and "location" not in hdr_joined:
        return out, seq
    if any(kw in hdr_joined for kw in _SKIP_TABLE_HDR_KWS):
        return out, seq
    # Skip linear stretch tables (From .. To dual chainages such as Service Roads, Slip Roads, Retaining Walls)
    if re.search(r"\bfrom\b", hdr_joined) and re.search(r"\bto\b", hdr_joined):
        return out, seq

    # Identify columns semantically from headers
    sr_col = ch_col = type_col = width_col = len_col = vclr_col = hclr_col = skew_col = prop_col = None
    span_cols: list[int] = []
    width_cols: list[int] = []

    for idx, h in enumerate(hdr_lows):
        if any(k in h for k in ("sr.", "sr ", "s. no", "sl.")) and sr_col is None:
            sr_col = idx
        elif ("design" in h and ("chainage" in h or "ch." in h)) or (("chainage" in h or "ch." in h) and ch_col is None):
            # Prefer Design Chainage over Existing Chainage if both exist
            if "design" in h or ch_col is None:
                ch_col = idx
        elif any(k in h for k in ("type of structure", "culvert type", "fob type", "structure type")) and type_col is None:
            type_col = idx
        elif any(k in h for k in ("span", "opening", "vent", "nos.", "size")):
            prev_is_x = idx > 0 and hdr_lows[idx - 1].strip() in {"x", "×"}
            if (not prev_is_x) and (
                "clear vent" in h or "total length" in h or "proposed length" in h or ("span length" in h and "nos" not in h)
            ):
                if len_col is None:
                    len_col = idx
            else:
                span_cols.append(idx)
        elif h.strip() in {"x", "×"} and span_cols:
            span_cols.append(idx)
        elif "vertical clearance" in h or "min. vertical" in h:
            vclr_col = idx
        elif "horizontal clearance" in h:
            hclr_col = idx
        elif "skew" in h:
            skew_col = idx
        elif "width" in h:
            width_cols.append(idx)
            if width_col is None:
                width_col = idx
        elif "length" in h and len_col is None:
            len_col = idx
        elif any(k in h for k in ("remark", "proposal", "new/", "reconstruct")) and prop_col is None:
            prop_col = idx

    # Include any intermediate split span columns (e.g., 'x' between Nos. and Span)
    if span_cols:
        for mid in range(min(span_cols), max(span_cols) + 1):
            if mid not in span_cols and mid not in width_cols:
                span_cols.append(mid)
        last_sp = max(span_cols)
        for extra in range(last_sp + 1, min(len(hdr_lows), last_sp + 3)):
            if extra not in (vclr_col, hclr_col, skew_col, len_col, prop_col) and extra not in width_cols and hdr_lows[extra] in {"", "x", "m", "(m)"}:
                span_cols.append(extra)

    # Determine chainage basis from column header + document role
    if ch_col is not None and "existing" in hdr_lows[ch_col]:
        default_basis = "existing"
    elif ch_col is not None and "design" in hdr_lows[ch_col]:
        default_basis = "design"
    elif tbl.doc_role == "schedule_a":
        default_basis = "existing"
    else:
        default_basis = "design"

    # Must either have a structure type column, a span/clearance column, or a structure heading
    heading_type = _infer_type_from_heading(tbl.heading_context)
    if heading_type is None and type_col is None and not span_cols and vclr_col is None:
        return out, seq

    # Guard against tables under non-structure headings (e.g., Drainage, Pavement, Safety Barrier)
    latest_heading = tbl.heading_context.split("|")[-1].strip().lower() if tbl.heading_context else ""
    if any(
        bad in latest_heading
        for bad in ("service road", "slip road", "junction", "intersection", "drain", "pavement", "lighting", "sign", "barrier", "tcs", "realignment", "bypass", "sharp curve")
    ):
        if type_col is None:
            return out, seq

    section_label = tbl.heading_context.split("|")[-1].strip() if tbl.heading_context else f"Page {tbl.page}"

    for row in tbl.rows:
        row_joined = " ".join(c.text for c in row if c.text)
        if not row_joined.strip() or row_joined.strip().lower() in {"nil", "none", "-"}:
            continue
        if re.search(r"^\s*total\b", row_joined, re.I):
            continue

        # Extract chainage
        ch_cell = row[ch_col] if (ch_col is not None and ch_col < len(row)) else None
        if ch_cell is None or not ch_cell.text.strip():
            # Fallback: scan row for a plus-chainage cell
            ch_cell = next((c for c in row if re.search(r"\b\d{1,3}\+\d{3}", c.text)), None)
        if ch_cell is None:
            continue

        ch_res = parse_chainage(ch_cell.text, context_basis=default_basis)
        if not ch_res.ok:
            continue

        # Determine structure type (row cell wins if valid, else heading context)
        raw_type = ""
        canon_type = "unknown"
        family = "unknown"
        if type_col is not None and type_col < len(row) and row[type_col].text.strip():
            raw_type = row[type_col].text.strip()
            t_res = normalize_structure_type(raw_type)
            if t_res.ok:
                canon_type, family = t_res.canonical_type, t_res.family
        if canon_type == "unknown" and heading_type is not None:
            canon_type, family, raw_type = heading_type
        if canon_type == "unknown":
            continue

        # Refine generic 'culvert' -> 'box_culvert' when Vertical Clearance column or 3D box dimensions exist
        if canon_type == "culvert" and (vclr_col is not None or "box" in tbl.heading_context.lower()):
            canon_type = "box_culvert"
            family = "culvert"
        # Refine Canal Syphon rows (Type of Crossing == Canal with 1 x 2 under Major Bridge heading)
        if canon_type == "major_bridge" and any(c.text.strip().lower() == "canal" for c in row) and (
            any("1 x 2" in c.text or "1x2" in c.text for c in row)
        ):
            canon_type = "canal_syphon"
            family = "culvert"

        # Span arrangement (exclude width columns from fallback scan!)
        raw_span, span_cells = _reconstruct_row_span(row, span_cols, exclude_cols=set(width_cols))
        span_res = parse_span_arrangement(raw_span) if raw_span else None

        # Width (handles twin-deck notation '2 x 11.1' and LHS+RHS split columns)
        width_val = None
        width_cell = None
        if width_cols:
            w_vals = [(_parse_width_m(row[ci].text), row[ci]) for ci in width_cols if ci < len(row)]
            valid_w = [(v, c) for v, c in w_vals if v is not None and v > 0]
            if valid_w:
                width_val, width_cell = valid_w[0]
                if len(valid_w) >= 2 and valid_w[0][0] <= 16.0 and valid_w[1][0] <= 16.0 and "lhs" in hdr_joined and "rhs" in hdr_joined:
                    width_val = round(valid_w[0][0] + valid_w[1][0], 2)

        len_cell = row[len_col] if (len_col is not None and len_col < len(row)) else None
        len_val = safe_float(len_cell.text) if len_cell else None
        if len_val is None and span_res and span_res.ok:
            len_val = span_res.total_span_m

        vclr_cell = row[vclr_col] if (vclr_col is not None and vclr_col < len(row)) else None
        vclr_val = safe_float(vclr_cell.text) if vclr_cell else None
        if vclr_val is None and span_res and span_res.ok and span_res.height_m is not None:
            vclr_val = span_res.height_m

        hclr_cell = row[hclr_col] if (hclr_col is not None and hclr_col < len(row)) else None
        hclr_val = safe_float(hclr_cell.text) if hclr_cell else None
        if hclr_val is None and canon_type in {"vup", "lvup", "svup", "pup", "cup"} and span_res and span_res.ok:
            hclr_val = span_res.max_span_m

        skew_cell = row[skew_col] if (skew_col is not None and skew_col < len(row)) else None
        skew_val = None
        if skew_cell and skew_cell.text.strip() not in {"", "-", "--", "—", "nil"}:
            m_sk = _SKEW_RE.search(skew_cell.text)
            if m_sk:
                skew_val = float(m_sk.group(1))

        prop_cell = row[prop_col] if (prop_col is not None and prop_col < len(row)) else None
        proposal = prop_cell.text.strip() if prop_cell else None

        m_drg = _DRAWING_REF_RE.search(row_joined)
        drawing_ref = m_drg.group(0) if m_drg else None

        sr_no = row[sr_col].text.strip().rstrip(".") if (sr_col is not None and sr_col < len(row)) else None

        # Assemble per-field provenance evidence
        ev: dict[str, Any] = {
            "row": make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="structure_row",
                extracted_value=f"{canon_type} @ {ch_res.formatted}",
                raw_text=row_joined[:240],
                locator=f"Page {tbl.page}, Table {tbl.table_idx + 1}, row {row[0].row_idx + 1}",
                page=tbl.page,
                bbox=union_bbox(row),
                extraction_method=ch_cell.method,
                extraction_confidence=min(ch_cell.confidence, ch_res.confidence),
            ),
            "chainage": make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="chainage",
                extracted_value=ch_res.formatted,
                raw_text=ch_cell.text,
                locator=ch_cell.locator,
                page=tbl.page,
                bbox=ch_cell.bbox,
                extraction_method=ch_cell.method,
                extraction_confidence=min(ch_cell.confidence, ch_res.confidence),
            ),
        }
        if span_cells and raw_span:
            ev["span_arrangement"] = make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="span_arrangement",
                extracted_value=span_res.canonical_str if (span_res and span_res.ok) else raw_span,
                raw_text=raw_span,
                locator=span_cells[0].locator,
                page=tbl.page,
                bbox=union_bbox(span_cells),
                extraction_method=span_cells[0].method,
                extraction_confidence=span_cells[0].confidence,
            )
        if width_cell and width_val is not None:
            ev["width_m"] = make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="width_m",
                extracted_value=width_val,
                raw_text=width_cell.text,
                locator=width_cell.locator,
                page=tbl.page,
                bbox=width_cell.bbox,
                extraction_method=width_cell.method,
                extraction_confidence=width_cell.confidence,
            )
        if vclr_cell and vclr_val is not None:
            ev["vertical_clearance_m"] = make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="vertical_clearance_m",
                extracted_value=vclr_val,
                raw_text=vclr_cell.text,
                locator=vclr_cell.locator,
                page=tbl.page,
                bbox=vclr_cell.bbox,
                extraction_method=vclr_cell.method,
                extraction_confidence=vclr_cell.confidence,
            )
        if skew_cell is not None:
            ev["skew_deg"] = make_evidence_dict(
                doc_id=tbl.doc_id,
                doc_name=tbl.doc_name,
                field_name="skew_deg",
                extracted_value=skew_val if skew_val is not None else 0.0,
                raw_text=skew_cell.text or "-",
                locator=skew_cell.locator,
                page=tbl.page,
                bbox=skew_cell.bbox,
                extraction_method=skew_cell.method,
                extraction_confidence=skew_cell.confidence,
            )

        seq += 1
        out.append(
            {
                "structure_id": f"STR-{seq:05d}",
                "doc_id": tbl.doc_id,
                "doc_role": tbl.doc_role,
                "source_section": f"p{tbl.page} {section_label[:80]}",
                "serial_no": sr_no,
                "structure_type": canon_type,
                "structure_family": family,
                "raw_type": raw_type,
                "chainage_m": ch_res.meters,
                "chainage_end_m": None,
                "chainage_basis": ch_res.basis,
                "raw_chainage": ch_cell.text,
                "span_arrangement": span_res.canonical_str if (span_res and span_res.ok) else raw_span,
                "span_count": span_res.span_count if (span_res and span_res.ok) else None,
                "total_span_m": span_res.total_span_m if (span_res and span_res.ok) else None,
                "max_span_m": span_res.max_span_m if (span_res and span_res.ok) else None,
                "length_m": len_val,
                "width_m": width_val,
                "vertical_clearance_m": vclr_val,
                "horizontal_clearance_m": hclr_val,
                "skew_deg": skew_val,
                "proposal": proposal,
                "drawing_ref": drawing_ref,
                "cost_amount": None,
                "evidence_json": json.dumps(ev, ensure_ascii=False),
                "extraction_method": "pdfplumber_structure_parser",
                "extraction_confidence": round(min(ch_cell.confidence, ch_res.confidence), 3),
            }
        )

    return out, seq


def _extract_structures_from_boq_excel(
    store: CanonicalStore,
    doc: dict[str, Any],
    profile: dict[str, Any],
    seq_start: int,
) -> tuple[list[dict[str, Any]], int]:
    """Extract structure rows from active BOQ structure sheets (e.g., Bridge, Culvert, Grade Separator)."""
    out: list[dict[str, Any]] = []
    seq = seq_start
    boq_cfg = profile.get("boq", {})
    target_names = {s.lower() for s in boq_cfg.get("structure_sheet_names", ["bridge", "culvert", "grade separator"])}

    sheets = reconstruct_excel_sheets(store, doc)
    for sheet_name, rows_map in sheets.items():
        if sheet_name.strip().lower() not in target_names:
            continue

        # Detect header row containing Chainage + Structure/Type
        hdr_row = None
        col_map: dict[str, int] = {}
        for r_idx in sorted(rows_map.keys())[:10]:
            cols = rows_map[r_idx]
            cmap: dict[str, int] = {}
            for ci, cell in sorted(cols.items()):
                low = " ".join(cell.text.lower().split())
                if ("sl" in low or "sr" in low) and "no" in low and "sr" not in cmap:
                    cmap["sr"] = ci
                elif "design chainage" in low:
                    cmap["chainage"] = ci
                elif "chainage" in low and "existing" not in low and "chainage" not in cmap:
                    cmap["chainage"] = ci
                elif ("structure" in low and "proposed" not in low and "existing" not in low) or "type of structure" in low:
                    if "type" not in cmap:
                        cmap["type"] = ci
                elif any(k in low for k in ("proposed structure", "span", "size")) and "span" not in cmap:
                    cmap["span"] = ci
                elif "skew" in low and "skew" not in cmap:
                    cmap["skew"] = ci
                elif "deck width" in low or "total width" in low or "width" in low:
                    if "existing" not in low and "width" not in cmap:
                        cmap["width"] = ci
                elif "proposal" in low and "proposal" not in cmap:
                    cmap["proposal"] = ci
                elif "amount" in low and "amount" not in cmap:
                    cmap["amount"] = ci
            if "chainage" in cmap and ("type" in cmap or "span" in cmap):
                hdr_row = r_idx
                col_map = cmap
                break

        if hdr_row is None:
            continue

        active_section_type: str | None = None
        for r_idx in sorted(rows_map.keys()):
            if r_idx <= hdr_row:
                continue
            cols = rows_map[r_idx]
            row_vals = [c.text for c in cols.values()]
            row_joined = " ".join(row_vals)
            if not row_joined.strip() or re.search(r"^\s*total\b", row_joined, re.I):
                continue

            # Detect sub-banner rows inside a sheet (e.g., "Major Bridges", "Box Culvert", "Pipe Culvert")
            if len(cols) <= 2:
                t_probe = normalize_structure_type(row_joined)
                if t_probe.ok:
                    active_section_type = t_probe.canonical_type
                continue

            ch_c = cols.get(col_map["chainage"])
            if ch_c is None:
                continue
            ch_res = parse_chainage(ch_c.text, context_basis="design", default_unit="m")
            if not ch_res.ok:
                continue

            type_c = cols.get(col_map["type"]) if "type" in col_map else None
            raw_type = type_c.text if type_c else (active_section_type or sheet_name)
            t_res = normalize_structure_type(raw_type)
            if not t_res.ok and active_section_type:
                t_res = normalize_structure_type(active_section_type)
            if not t_res.ok:
                continue

            # Span may span 3 cells (count | x | span) like ['4', 'x', '8']
            span_raw = None
            span_cells: list[CellInfo] = []
            if "span" in col_map:
                sp_ci = col_map["span"]
                c0 = cols.get(sp_ci)
                c1 = cols.get(sp_ci + 1)
                c2 = cols.get(sp_ci + 2)
                if c0 and c1 and c2 and c1.text.strip().lower() in {"x", "×", "*"}:
                    span_cells = [c0, c1, c2]
                    span_raw = f"{c0.text} x {c2.text}"
                elif c0:
                    span_cells = [c0]
                    span_raw = c0.text
            span_res = parse_span_arrangement(span_raw) if span_raw else None

            width_c = cols.get(col_map["width"]) if "width" in col_map else None
            skew_c = cols.get(col_map["skew"]) if "skew" in col_map else None
            prop_c = cols.get(col_map["proposal"]) if "proposal" in col_map else None
            amt_c = cols.get(col_map["amount"]) if "amount" in col_map else None
            sr_c = cols.get(col_map["sr"]) if "sr" in col_map else None

            ev = {
                "row": make_evidence_dict(
                    doc_id=doc["doc_id"],
                    doc_name=doc["doc_name"],
                    field_name="structure_row",
                    extracted_value=f"{t_res.canonical_type} @ {ch_res.formatted}",
                    raw_text=row_joined[:240],
                    locator=ch_c.locator,
                    sheet=sheet_name,
                    cell=ch_c.cell_ref,
                    extraction_method="openpyxl_structure_parser",
                    extraction_confidence=0.97,
                ),
                "chainage": make_evidence_dict(
                    doc_id=doc["doc_id"],
                    doc_name=doc["doc_name"],
                    field_name="chainage",
                    extracted_value=ch_res.formatted,
                    raw_text=ch_c.text,
                    locator=ch_c.locator,
                    sheet=sheet_name,
                    cell=ch_c.cell_ref,
                    extraction_method="openpyxl_structure_parser",
                    extraction_confidence=0.97,
                ),
            }
            if span_cells and span_raw:
                ev["span_arrangement"] = make_evidence_dict(
                    doc_id=doc["doc_id"],
                    doc_name=doc["doc_name"],
                    field_name="span_arrangement",
                    extracted_value=span_res.canonical_str if (span_res and span_res.ok) else span_raw,
                    raw_text=span_raw,
                    locator=span_cells[0].locator,
                    sheet=sheet_name,
                    cell=span_cells[0].cell_ref,
                    extraction_method="openpyxl_structure_parser",
                    extraction_confidence=0.97,
                )

            seq += 1
            out.append(
                {
                    "structure_id": f"STR-{seq:05d}",
                    "doc_id": doc["doc_id"],
                    "doc_role": "boq",
                    "source_section": f"Sheet '{sheet_name}'",
                    "serial_no": sr_c.text if sr_c else None,
                    "structure_type": t_res.canonical_type,
                    "structure_family": t_res.family,
                    "raw_type": raw_type,
                    "chainage_m": ch_res.meters,
                    "chainage_end_m": None,
                    "chainage_basis": "design",
                    "raw_chainage": ch_c.text,
                    "span_arrangement": span_res.canonical_str if (span_res and span_res.ok) else span_raw,
                    "span_count": span_res.span_count if (span_res and span_res.ok) else None,
                    "total_span_m": span_res.total_span_m if (span_res and span_res.ok) else None,
                    "max_span_m": span_res.max_span_m if (span_res and span_res.ok) else None,
                    "length_m": span_res.total_span_m if (span_res and span_res.ok) else None,
                    "width_m": safe_float(width_c.text) if width_c else None,
                    "vertical_clearance_m": None,
                    "horizontal_clearance_m": span_res.max_span_m if (span_res and span_res.ok and t_res.family == "underpass") else None,
                    "skew_deg": safe_float(skew_c.text) if skew_c else None,
                    "proposal": prop_c.text if prop_c else None,
                    "drawing_ref": None,
                    "cost_amount": safe_float(amt_c.text) if amt_c else None,
                    "evidence_json": json.dumps(ev, ensure_ascii=False),
                    "extraction_method": "openpyxl_structure_parser",
                    "extraction_confidence": 0.97,
                }
            )

    return out, seq


def extract_structures_and_summaries(
    store: CanonicalStore,
    profile: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract all structures and structure-count summary tables across PDFs and BOQ workbooks."""
    all_structures: list[dict[str, Any]] = []
    all_summaries: list[dict[str, Any]] = []
    str_seq = 0
    sum_seq = 0

    for doc in store.get_documents():
        if doc["ext"] == ".pdf" and doc["role"] in {"schedule_a", "schedule_b", "schedule_c", "main_report", "other"}:
            tables = reconstruct_pdf_tables(store, doc)
            for tbl in tables:
                if _is_summary_count_table(tbl):
                    sums, sum_seq = _extract_summary_counts_from_table(tbl, sum_seq)
                    all_summaries.extend(sums)
                else:
                    recs, str_seq = _extract_structures_from_pdf_table(tbl, str_seq)
                    all_structures.extend(recs)
        elif doc["ext"] == ".xlsx" and doc["role"] == "boq":
            recs, str_seq = _extract_structures_from_boq_excel(store, doc, profile, str_seq)
            all_structures.extend(recs)

    store.insert_structures(all_structures)
    store.insert_structure_summaries(all_summaries)
    return all_structures, all_summaries
