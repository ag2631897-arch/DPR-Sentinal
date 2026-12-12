"""Helper utilities for the Streamlit Review UI (separated for clean unit testing)."""

from __future__ import annotations

import pathlib
from typing import Any

import pandas as pd
from openpyxl.utils import column_index_from_string

from dprsentinel.ingest.pdf_ingest import render_pdf_bbox_crop, render_pdf_page_with_highlight
from dprsentinel.store.db import CanonicalStore


def parse_row_from_cell_ref(cell_ref: str | None) -> int | None:
    if not cell_ref:
        return None
    digits = "".join(ch for ch in cell_ref if ch.isdigit())
    return int(digits) if digits else None


def parse_col_from_cell_ref(cell_ref: str | None) -> int | None:
    if not cell_ref:
        return None
    letters = "".join(ch for ch in cell_ref if ch.isalpha())
    if not letters:
        return None
    try:
        return int(column_index_from_string(letters))
    except Exception:
        return None


def get_excel_cell_context(
    store: CanonicalStore,
    doc_id: str,
    sheet: str,
    target_row: int,
    *,
    target_col: int | None = None,
    radius: int = 3,
    max_cols: int = 8,
) -> pd.DataFrame:
    """Return a ±radius row slice around target_row, keeping target_col visible in view."""
    lo = max(1, target_row - radius)
    hi = target_row + radius
    rows = store.conn.execute(
        """
        SELECT row_idx, col_idx, cell_ref, raw_text
        FROM elements
        WHERE doc_id = ? AND sheet = ? AND row_idx BETWEEN ? AND ?
        ORDER BY row_idx, col_idx
        """,
        (doc_id, sheet, lo, hi),
    ).fetchall()
    if not rows:
        return pd.DataFrame()

    all_cols = sorted({int(r["col_idx"]) for r in rows})
    if target_col is not None and len(all_cols) > max_cols:
        # Center column window around target_col while preserving leftmost ID/Chainage cols
        keep = set(all_cols[:2])
        lo_c = max(1, target_col - 2)
        hi_c = target_col + 3
        for c in all_cols:
            if lo_c <= c <= hi_c:
                keep.add(c)
        selected_cols = sorted(keep)[:max_cols]
    else:
        selected_cols = all_cols[:max_cols]

    selected_set = set(selected_cols)
    row_nums = sorted({int(r["row_idx"]) for r in rows})
    col_idx_to_lbl: dict[int, str] = {}
    grid: dict[int, dict[str, str]] = {
        rn: {"Row": f"▶ {rn}" if rn == target_row else str(rn)} for rn in row_nums
    }
    for r in rows:
        ci = int(r["col_idx"])
        if ci in selected_set:
            col_lbl = str(r["cell_ref"]).rstrip("0123456789")
            col_idx_to_lbl[ci] = col_lbl
            val = str(r["raw_text"]).replace("\n", " ").strip()
            if len(val) > 52:
                val = val[:49] + "…"
            grid[int(r["row_idx"])][col_lbl] = val
    ordered_cols = ["Row"] + [col_idx_to_lbl[c] for c in selected_cols if c in col_idx_to_lbl]
    return pd.DataFrame([grid[rn] for rn in row_nums]).reindex(columns=ordered_cols).fillna("")


def render_evidence_pdf_png(
    store: CanonicalStore,
    doc_id: str,
    page: int,
    bbox: list[float] | None,
    *,
    dpi: int = 145,
    zoomed: bool = False,
) -> bytes | None:
    """Render highlighted PDF page (or zoomed crop) PNG bytes for an evidence item."""
    doc = store.get_document(doc_id)
    if not doc or doc["ext"] != ".pdf":
        return None
    pdf_path = pathlib.Path(doc["abs_path"])
    if not pdf_path.is_file():
        return None
    try:
        if zoomed and bbox is not None and len(bbox) == 4:
            return render_pdf_bbox_crop(pdf_path, int(page), bbox, dpi=220)
        return render_pdf_page_with_highlight(pdf_path, int(page), bbox, dpi=dpi)
    except Exception:
        return None


def build_findings_dataframe(findings: list[Any]) -> pd.DataFrame:
    rows = []
    for f in findings:
        doc_names = list(dict.fromkeys(ev.doc_name for ev in f.evidence))
        doc_pair = " ↔ ".join(doc_names[:2])
        delta_val = f.computed.get("delta") or f.computed.get("delta_m") or ""
        unit = f.computed.get("unit", "")
        delta_disp = f"{delta_val} {unit}".strip() if delta_val != "" else "—"
        rows.append(
            {
                "ID": f.id,
                "Severity": f.severity,
                "Rule": f.rule_id,
                "Category": f.category.replace("_", " ").title(),
                "Title": f.title,
                "Documents": doc_pair,
                "Delta": delta_disp,
                "Conf.": f"{f.confidence:.2f}",
                "Verify": "Yes" if f.needs_verification else "No",
                "Status": f.review.status.title(),
            }
        )
    return pd.DataFrame(rows)
