"""BOQ / Cost Estimate extractor for Excel workbooks (M3)."""

from __future__ import annotations

import json
import re
from typing import Any

from dprsentinel.extract.table_utils import (
    CellInfo,
    make_evidence_dict,
    reconstruct_excel_sheets,
    safe_float,
)
from dprsentinel.normalize import normalize_unit_name
from dprsentinel.store.db import CanonicalStore

_EXCEL_ERRORS = {"#REF!", "#VALUE!", "#N/A", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"}
_TOTAL_RE = re.compile(r"\b(?:total|sub\s*-?\s*total|grand\s*total|say\s*rs|carry\s*over|c/o)\b", re.I)
_NON_COST_TOTAL_RE = re.compile(r"\b(?:total\s+(?:area|length|qty|quantity|weight|volume|nos)|per\s*sq|cost\s*per)\b", re.I)


def _find_header_row(
    rows_map: dict[int, dict[int, CellInfo]],
    max_scan: int = 15,
) -> tuple[int | None, dict[str, int]]:
    """Detect column indices for BOQ abstract or recap sheets from header keywords."""
    for r_idx in sorted(rows_map.keys())[:max_scan]:
        cols = rows_map[r_idx]
        mapping: dict[str, int] = {}
        for c_idx, cell in sorted(cols.items()):
            txt = " ".join(cell.text.lower().split())
            if not txt:
                continue
            if ("sr" in txt or "s. no" in txt or "sl" in txt) and "no" in txt and "sr_no" not in mapping:
                mapping["sr_no"] = c_idx
            elif any(k in txt for k in ("quantity", "qty")) and "quantity" not in mapping:
                mapping["quantity"] = c_idx
            elif ("description" in txt or "particular" in txt) and "description" not in mapping:
                mapping["description"] = c_idx
            elif ("reference" in txt or "item no" in txt or "item code" in txt or "sor" in txt) and "item_code" not in mapping:
                mapping["item_code"] = c_idx
            elif "rate" in txt and "rate" not in mapping:
                mapping["rate"] = c_idx
            elif "amount" in txt and "old" not in txt and "cr" not in txt and "amount" not in mapping:
                mapping["amount"] = c_idx
            elif ("unit" in txt or txt == "per") and "unit" not in mapping:
                mapping["unit"] = c_idx
        # Abstract sheet signature: description + quantity + rate + amount
        if {"description", "quantity", "rate", "amount"}.issubset(mapping.keys()):
            return r_idx, mapping
        # Recap sheet signature: description + amount (without quantity/rate)
        if {"description", "amount"}.issubset(mapping.keys()) and "sr_no" in mapping:
            return r_idx, mapping
    return None, {}


def extract_boq(
    store: CanonicalStore,
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract BOQ line items, subtotals, recap items, and Excel formula errors from BOQ workbooks."""
    boq_cfg = profile.get("boq", {})
    abs_prefixes = tuple(p.lower() for p in boq_cfg.get("abstract_sheet_prefixes", ["abs-", "abs ", "abs.", "abstract"]))
    recap_kws = tuple(k.lower() for k in boq_cfg.get("recap_sheet_keywords", ["recap"]))

    records: list[dict[str, Any]] = []
    seq = 0

    for doc in store.get_documents():
        if doc["ext"] != ".xlsx" or doc["role"] != "boq":
            continue
        doc_id = doc["doc_id"]
        doc_name = doc["doc_name"]
        sheets = reconstruct_excel_sheets(store, doc)

        for sheet_name, rows_map in sheets.items():
            s_lower = sheet_name.strip().lower()
            is_abs = s_lower.startswith(abs_prefixes)
            is_recap = any(kw in s_lower for kw in recap_kws)
            if not (is_abs or is_recap):
                continue

            hdr_row, col_map = _find_header_row(rows_map)
            if hdr_row is None:
                continue

            for r_idx in sorted(rows_map.keys()):
                if r_idx <= hdr_row:
                    continue
                cols = rows_map[r_idx]

                def _get(
                    key: str,
                    _cols: dict[int, CellInfo] = cols,
                    _cmap: dict[str, int] = col_map,
                ) -> CellInfo | None:
                    ci = _cmap.get(key)
                    return _cols.get(ci) if ci is not None else None

                desc_c = _get("description")
                sr_c = _get("sr_no")
                code_c = _get("item_code")
                qty_c = _get("quantity")
                rate_c = _get("rate")
                amt_c = _get("amount")
                unit_c = _get("unit")

                row_texts = [c.text for c in cols.values()]
                has_excel_err = any(t.upper() in _EXCEL_ERRORS for t in row_texts)

                desc_text = desc_c.text if desc_c else ""
                amt_val = safe_float(amt_c.text) if amt_c else None
                qty_val = safe_float(qty_c.text) if qty_c else None
                rate_val = safe_float(rate_c.text) if rate_c else None

                # Build provenance evidence dict anchored on amount/description cell
                anchor = amt_c or desc_c or next(iter(cols.values()))
                ev = {
                    "row": make_evidence_dict(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        field_name="boq_row",
                        extracted_value=amt_val if amt_val is not None else anchor.text,
                        raw_text=" | ".join(t[:60] for t in row_texts[:8]),
                        locator=anchor.locator,
                        sheet=sheet_name,
                        cell=anchor.cell_ref,
                        extraction_method="openpyxl_boq_parser",
                        extraction_confidence=0.0 if has_excel_err else 0.98,
                    )
                }
                for fname, cell in [
                    ("quantity", qty_c),
                    ("rate", rate_c),
                    ("amount", amt_c),
                    ("unit", unit_c),
                    ("description", desc_c),
                    ("item_code", code_c),
                ]:
                    if cell is not None:
                        ev[fname] = make_evidence_dict(
                            doc_id=doc_id,
                            doc_name=doc_name,
                            field_name=fname,
                            extracted_value=cell.text,
                            raw_text=cell.text,
                            locator=cell.locator,
                            sheet=sheet_name,
                            cell=cell.cell_ref,
                            extraction_method="openpyxl_boq_parser",
                            extraction_confidence=0.0 if cell.text.upper() in _EXCEL_ERRORS else 0.99,
                        )

                if has_excel_err:
                    seq += 1
                    err_cells = [c for c in cols.values() if c.text.upper() in _EXCEL_ERRORS]
                    records.append(
                        {
                            "boq_id": f"BOQ-{seq:05d}",
                            "doc_id": doc_id,
                            "sheet": sheet_name,
                            "row_idx": r_idx,
                            "item_kind": "excel_error",
                            "item_code": code_c.text if code_c else None,
                            "sr_no": sr_c.text if sr_c else None,
                            "description": desc_text or f"Excel error in {err_cells[0].cell_ref}",
                            "unit": unit_c.text if unit_c else None,
                            "canonical_unit": normalize_unit_name(unit_c.text)[0] if unit_c else None,
                            "quantity": qty_val,
                            "rate": rate_val,
                            "amount": amt_val,
                            "location": sheet_name,
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "openpyxl_boq_parser",
                            "extraction_confidence": 0.99,
                        }
                    )
                    continue

                # Check subtotal / total rows (excluding non-monetary totals such as "Total Area :")
                row_label = " ".join(c.text for c in cols.values() if safe_float(c.text) is None)
                if _TOTAL_RE.search(row_label) and not _NON_COST_TOTAL_RE.search(row_label) and amt_val is not None:
                    seq += 1
                    records.append(
                        {
                            "boq_id": f"BOQ-{seq:05d}",
                            "doc_id": doc_id,
                            "sheet": sheet_name,
                            "row_idx": r_idx,
                            "item_kind": "subtotal",
                            "item_code": None,
                            "sr_no": sr_c.text if sr_c else None,
                            "description": desc_text or row_label[:120],
                            "unit": None,
                            "canonical_unit": None,
                            "quantity": None,
                            "rate": None,
                            "amount": amt_val,
                            "location": sheet_name,
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "openpyxl_boq_parser",
                            "extraction_confidence": 0.98,
                        }
                    )
                    continue

                if is_recap:
                    if desc_text and amt_val is not None and (sr_c is not None and re.match(r"^\d+", sr_c.text)):
                        seq += 1
                        records.append(
                            {
                                "boq_id": f"BOQ-{seq:05d}",
                                "doc_id": doc_id,
                                "sheet": sheet_name,
                                "row_idx": r_idx,
                                "item_kind": "recap_item",
                                "item_code": code_c.text if code_c else None,
                                "sr_no": sr_c.text,
                                "description": desc_text,
                                "unit": None,
                                "canonical_unit": None,
                                "quantity": None,
                                "rate": None,
                                "amount": amt_val,
                                "location": sheet_name,
                                "evidence_json": json.dumps(ev, ensure_ascii=False),
                                "extraction_method": "openpyxl_boq_parser",
                                "extraction_confidence": 0.98,
                            }
                        )
                    continue

                # Standard abstract line item: must have non-numeric description + numeric qty, rate, amount
                if desc_text and not desc_text.strip().isdigit() and len(desc_text.strip()) >= 3 and qty_val is not None and rate_val is not None and amt_val is not None:
                    # Sometimes item code appears on the row immediately below (e.g. "Item No. 3.16")
                    item_code = code_c.text if code_c else None
                    if not item_code:
                        next_row = rows_map.get(r_idx + 1) or rows_map.get(r_idx + 2)
                        if next_row:
                            nxt_txt = " ".join(c.text for c in next_row.values())
                            m_code = re.search(r"Item\s*No\.?\s*([A-Za-z0-9.()/\-]+)", nxt_txt, re.I)
                            if m_code:
                                item_code = m_code.group(1)

                    unit_raw = unit_c.text if unit_c else None
                    canon_u = normalize_unit_name(unit_raw)[0] if unit_raw else None
                    seq += 1
                    records.append(
                        {
                            "boq_id": f"BOQ-{seq:05d}",
                            "doc_id": doc_id,
                            "sheet": sheet_name,
                            "row_idx": r_idx,
                            "item_kind": "line_item",
                            "item_code": item_code,
                            "sr_no": sr_c.text if sr_c else None,
                            "description": desc_text,
                            "unit": unit_raw,
                            "canonical_unit": canon_u,
                            "quantity": qty_val,
                            "rate": rate_val,
                            "amount": amt_val,
                            "location": sheet_name,
                            "evidence_json": json.dumps(ev, ensure_ascii=False),
                            "extraction_method": "openpyxl_boq_parser",
                            "extraction_confidence": 0.98,
                        }
                    )

    store.insert_boq_items(records)
    return records
