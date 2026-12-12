"""Helper utilities for the Streamlit Review UI (separated for clean unit testing)."""

from __future__ import annotations

import pathlib
from typing import Any

import pandas as pd

from dprsentinel.ingest.pdf_ingest import render_pdf_page_with_highlight
from dprsentinel.store.db import CanonicalStore


def get_excel_cell_context(
    store: CanonicalStore,
    doc_id: str,
    sheet: str,
    target_row: int,
    *,
    radius: int = 3,
) -> pd.DataFrame:
    """Return a ±radius row slice around target_row from ingested Excel elements."""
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
    max_col = min(10, max(int(r["col_idx"]) for r in rows))
    row_nums = sorted({int(r["row_idx"]) for r in rows})
    grid: dict[int, dict[str, str]] = {rn: {"Row": f"{'>> ' if rn == target_row else ''}{rn}"} for rn in row_nums}
    for r in rows:
        ci = int(r["col_idx"])
        if ci <= max_col:
            col_lbl = str(r["cell_ref"]).rstrip("0123456789")
            grid[int(r["row_idx"])][col_lbl] = str(r["raw_text"])[:70]
    return pd.DataFrame([grid[rn] for rn in row_nums]).fillna("")


def render_evidence_pdf_png(
    store: CanonicalStore,
    doc_id: str,
    page: int,
    bbox: list[float] | None,
    *,
    dpi: int = 140,
) -> bytes | None:
    """Render highlighted PDF page PNG bytes for an evidence item, or None if unavailable."""
    doc = store.get_document(doc_id)
    if not doc or doc["ext"] != ".pdf":
        return None
    pdf_path = pathlib.Path(doc["abs_path"])
    if not pdf_path.is_file():
        return None
    try:
        return render_pdf_page_with_highlight(pdf_path, int(page), bbox, dpi=dpi)
    except Exception:
        return None


def parse_row_from_cell_ref(cell_ref: str | None) -> int | None:
    if not cell_ref:
        return None
    digits = "".join(ch for ch in cell_ref if ch.isdigit())
    return int(digits) if digits else None


def build_findings_dataframe(findings: list[Any]) -> pd.DataFrame:
    rows = []
    for f in findings:
        doc_names = list(dict.fromkeys(ev.doc_name for ev in f.evidence))
        doc_pair = " ↔ ".join(doc_names[:2])
        delta_val = f.computed.get("delta") or f.computed.get("delta_m") or ""
        rows.append(
            {
                "ID": f.id,
                "Severity": f.severity,
                "Rule": f.rule_id,
                "Category": f.category,
                "Title": f.title,
                "Documents": doc_pair,
                "Delta": str(delta_val),
                "Confidence": f"{f.confidence:.2f}",
                "Verify": "Yes" if f.needs_verification else "No",
                "Status": f.review.status,
            }
        )
    return pd.DataFrame(rows)
