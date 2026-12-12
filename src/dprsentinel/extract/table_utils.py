"""Shared table-grid reconstruction and provenance helpers for M3 extractors."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from dprsentinel.normalize import parse_chainage
from dprsentinel.store.db import CanonicalStore


@dataclass
class CellInfo:
    text: str
    bbox: list[float] | None
    locator: str
    page: int | None
    sheet: str | None
    cell_ref: str | None
    method: str
    confidence: float
    row_idx: int
    col_idx: int


@dataclass
class ReconstructedTable:
    doc_id: str
    doc_name: str
    doc_role: str
    page: int
    table_idx: int
    y_top: float
    heading_context: str
    headers: list[str]
    header_row_count: int
    rows: list[list[CellInfo]] = field(default_factory=list)


_SERIAL_RE = re.compile(r"^\d{1,3}\.?$")
_SECTION_HEADING_RE = re.compile(
    r"^(?:"
    r"\d+\.\d+(?:\.\d+){0,2}\.?\s+[A-Za-z]"
    r"|[A-Z]\.\s+[A-Za-z]"
    r"|Table\s+\d+[\-–.]\d+"
    r"|Annexure\s*[-–]?\s*[IVX0-9]+"
    r"|(?:Major|Minor)\s+Bridges?"
    r"|(?:Box|Pipe|Slab)\s+Culverts?"
    r"|Canal\s+Syphons?"
    r"|Flyovers?"
    r"|Vehicular\s+Underpass"
    r"|Light\s+Vehicular\s+Underpass"
    r"|Pedestrian\s+Underpass"
    r"|Foot\s+Over\s+Bridge"
    r"|ROB\b|RUB\b|VUP\b|LVUP\b|SVUP\b|PUP\b|FOB\b"
    r")",
    re.I,
)
_NON_HEADING_DATA_RE = re.compile(
    r"^(?:\d+\s*[xX×*]\s*\d+|\d+\s+Nos\.?|\d+\s+m\b)",
    re.I,
)
_RUNNING_HEADER_RE = re.compile(
    r"^(?:National Highways Authority of India|Upgradation of Existing|Consultancy Services|"
    r"DRAFT DETAILED PROJECT REPORT|GDRPL|to Design Ch\.|Sagbara\s*[–-]\s*Dediapada)",
    re.I,
)


def make_evidence_dict(
    *,
    doc_id: str,
    doc_name: str,
    field_name: str,
    extracted_value: Any,
    raw_text: str,
    locator: str,
    extraction_method: str,
    extraction_confidence: float,
    page: int | str | None = None,
    sheet: str | None = None,
    cell: str | None = None,
    bbox: list[float] | None = None,
) -> dict[str, Any]:
    return {
        "doc_id": doc_id,
        "doc_name": doc_name,
        "page": page,
        "sheet": sheet,
        "cell": cell,
        "locator": locator,
        "bbox": bbox,
        "field": field_name,
        "extracted_value": extracted_value,
        "raw_text": raw_text,
        "extraction_method": extraction_method,
        "extraction_confidence": round(float(extraction_confidence), 3),
    }


def union_bbox(cells: list[CellInfo]) -> list[float] | None:
    boxes = [c.bbox for c in cells if c.bbox is not None and len(c.bbox) == 4]
    if not boxes:
        return None
    return [
        round(min(b[0] for b in boxes), 2),
        round(min(b[1] for b in boxes), 2),
        round(max(b[2] for b in boxes), 2),
        round(max(b[3] for b in boxes), 2),
    ]


def _is_probable_data_row(row_texts: list[str]) -> bool:
    non_empty = [t.strip() for t in row_texts if t.strip()]
    if not non_empty:
        return False
    joined = " ".join(non_empty)
    # Header keywords guard
    lower = joined.lower()
    if any(
        kw in lower
        for kw in (
            "sr. no",
            "sl. no",
            "s. no",
            "design chainage",
            "existing chainage",
            "span arrangement",
            "vertical clearance",
            "skew angle",
            "roadway width",
            "from to",
        )
    ):
        return False
    # Check if row contains a plus-chainage (very strong data-row signal)
    if re.search(r"\b\d{1,3}\+\d{3}\b", joined):
        return True
    # Or starts with integer serial number + numeric/name content
    first = non_empty[0]
    if _SERIAL_RE.match(first) and len(non_empty) >= 2:
        # Exclude column-numbering rows like "1 2 3 4 5 6"
        if all(re.fullmatch(r"\d+", x) for x in non_empty[: min(4, len(non_empty))]):
            nums = [int(x) for x in non_empty[: min(4, len(non_empty))]]
            if nums == list(range(1, len(nums) + 1)):
                return False
        return True
    return False


def _is_noise_table(grid: list[list[CellInfo]]) -> bool:
    """Filter out page-number footer boxes and 1-column decorative header fragments."""
    if not grid:
        return True
    n_rows = len(grid)
    n_cols = len(grid[0])
    if n_cols <= 1:
        return True
    non_empty_texts = [c.text.strip() for row in grid for c in row if c.text.strip()]
    if len(non_empty_texts) <= 2:
        return True
    # Classic 3x3 Word page-footer box containing only a single page number
    if n_rows <= 3 and n_cols <= 3 and len(non_empty_texts) == 1 and non_empty_texts[0].isdigit():
        return True
    return False


def _collapse_empty_columns(grid: list[list[CellInfo]]) -> list[list[CellInfo]]:
    if not grid:
        return []
    n_cols = len(grid[0])
    keep_cols = [
        c for c in range(n_cols) if any(row[c].text.strip() != "" for row in grid)
    ]
    if not keep_cols:
        return []
    return [[row[c] for c in keep_cols] for row in grid]


def _merge_shifted_complementary_columns(
    header_rows: list[list[CellInfo]],
    data_rows: list[list[CellInfo]],
) -> tuple[list[str], list[list[CellInfo]]]:
    """Merge adjacent complementary column pairs caused by slightly misaligned Word cell borders."""
    n_cols = len(header_rows[0]) if header_rows else (len(data_rows[0]) if data_rows else 0)
    raw_headers = [
        " ".join(hr[c].text.strip() for hr in header_rows if hr[c].text.strip())
        for c in range(n_cols)
    ]
    if not header_rows or not data_rows or n_cols < 2:
        return raw_headers, data_rows

    col_has_data = [any(r[c].text.strip() != "" for r in data_rows) for c in range(n_cols)]
    merged_headers: list[str] = []
    merged_col_groups: list[list[int]] = []
    c = 0
    while c < n_cols:
        if c + 1 < n_cols:
            h0, d0 = bool(raw_headers[c]), col_has_data[c]
            h1, d1 = bool(raw_headers[c + 1]), col_has_data[c + 1]
            # Complementary pair: (data-only, header-only) OR (header-only, data-only)
            if (not h0 and d0 and h1 and not d1) or (h0 and not d0 and not h1 and d1):
                merged_headers.append(raw_headers[c] or raw_headers[c + 1])
                merged_col_groups.append([c, c + 1])
                c += 2
                continue
        merged_headers.append(raw_headers[c])
        merged_col_groups.append([c])
        c += 1

    new_rows: list[list[CellInfo]] = []
    for r in data_rows:
        new_r: list[CellInfo] = []
        for grp in merged_col_groups:
            if len(grp) == 1:
                new_r.append(r[grp[0]])
            else:
                c0, c1 = r[grp[0]], r[grp[1]]
                new_r.append(c0 if c0.text.strip() else c1)
        new_rows.append(new_r)
    return merged_headers, new_rows


def _extract_heading_lines(block_text: str) -> list[str]:
    out = []
    raw_lines = [" ".join(ln.strip().split()) for ln in block_text.splitlines() if ln.strip()]
    # Join orphan section numbers like "2.9.8" followed on next line by "Flyovers"
    merged_lines: list[str] = []
    i = 0
    while i < len(raw_lines):
        cur = raw_lines[i]
        if re.fullmatch(r"\d+(?:\.\d+){1,3}\.?", cur) and i + 1 < len(raw_lines):
            merged_lines.append(f"{cur} {raw_lines[i + 1]}")
            i += 2
        else:
            merged_lines.append(cur)
            i += 1
    for s in merged_lines:
        if not s or len(s) > 160:
            continue
        if _RUNNING_HEADER_RE.match(s):
            continue
        if s.isdigit() or _NON_HEADING_DATA_RE.match(s):
            continue
        if _SECTION_HEADING_RE.match(s):
            out.append(s)
    return out


def reconstruct_pdf_tables(
    store: CanonicalStore,
    doc: dict[str, Any],
) -> list[ReconstructedTable]:
    """Reconstruct normalized PDF tables with merged headers and heading context."""
    doc_id = doc["doc_id"]
    doc_name = doc["doc_name"]
    doc_role = doc["role"]

    # Gather text blocks by page sorted top-to-bottom
    text_blocks_by_page: dict[int, list[tuple[float, str]]] = defaultdict(list)
    for row in store.conn.execute(
        "SELECT page, bbox_json, raw_text FROM elements WHERE doc_id = ? AND element_type = 'text_block' ORDER BY page",
        (doc_id,),
    ).fetchall():
        bbox = json.loads(row["bbox_json"]) if row["bbox_json"] else [0.0, 0.0, 0.0, 0.0]
        text_blocks_by_page[int(row["page"])].append((float(bbox[1]), str(row["raw_text"])))
    for pg in text_blocks_by_page:
        text_blocks_by_page[pg].sort(key=lambda t: t[0])

    # Gather table cells grouped by (page, table_idx)
    raw_tables: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in store.conn.execute(
        """
        SELECT page, table_idx, row_idx, col_idx, locator, bbox_json, raw_text, method, confidence
        FROM elements
        WHERE doc_id = ? AND element_type = 'table_cell'
        ORDER BY page, table_idx, row_idx, col_idx
        """,
        (doc_id,),
    ).fetchall():
        raw_tables[(int(row["page"]), int(row["table_idx"]))].append(dict(row))

    results: list[ReconstructedTable] = []
    running_headings: list[str] = []
    prev_page = 0
    prev_y_consumed = -1.0

    for (page, t_idx) in sorted(raw_tables.keys()):
        # Flush any trailing headings below the last table on prev_page (e.g., "2.9.8 Flyovers" at bottom of p13)
        if prev_page > 0 and page > prev_page:
            for by, btxt in text_blocks_by_page.get(prev_page, []):
                if by > prev_y_consumed:
                    hs = _extract_heading_lines(btxt)
                    if hs:
                        running_headings = (running_headings + hs)[-5:]
            # Also scan any intermediate pages without tables
            for pg in range(prev_page + 1, page):
                for _, btxt in text_blocks_by_page.get(pg, []):
                    hs = _extract_heading_lines(btxt)
                    if hs:
                        running_headings = (running_headings + hs)[-5:]
            prev_y_consumed = -1.0
        elif prev_page == 0:
            for pg in range(1, page):
                for _, btxt in text_blocks_by_page.get(pg, []):
                    hs = _extract_heading_lines(btxt)
                    if hs:
                        running_headings = (running_headings + hs)[-5:]
        prev_page = page

        cells_raw = raw_tables[(page, t_idx)]
        max_r = max(c["row_idx"] for c in cells_raw) + 1
        max_c = max(c["col_idx"] for c in cells_raw) + 1

        # Build dense grid
        grid: list[list[CellInfo]] = [
            [
                CellInfo("", None, f"Page {page}, Table {t_idx + 1}", page, None, None, "pdfplumber_table", 0.96, r, c)
                for c in range(max_c)
            ]
            for r in range(max_r)
        ]
        y_vals = []
        for c in cells_raw:
            bbox = json.loads(c["bbox_json"]) if c["bbox_json"] else None
            if bbox:
                y_vals.append(float(bbox[1]))
            grid[c["row_idx"]][c["col_idx"]] = CellInfo(
                text=" ".join(str(c["raw_text"]).split()),
                bbox=bbox,
                locator=c["locator"],
                page=page,
                sheet=None,
                cell_ref=None,
                method=c["method"],
                confidence=float(c["confidence"]),
                row_idx=int(c["row_idx"]),
                col_idx=int(c["col_idx"]),
            )

        y_top = min(y_vals) if y_vals else 0.0

        # Gather headings on the current page between previous table and this table
        page_headings_above: list[str] = []
        for by, btxt in text_blocks_by_page.get(page, []):
            if prev_y_consumed < by <= y_top + 6.0:
                page_headings_above.extend(_extract_heading_lines(btxt))
        if page_headings_above:
            running_headings = (running_headings + page_headings_above)[-5:]
        prev_y_consumed = max(prev_y_consumed, y_top + 6.0)

        if _is_noise_table(grid):
            continue

        grid = _collapse_empty_columns(grid)
        if not grid or len(grid[0]) <= 1:
            continue

        # Split header rows vs data rows
        first_data_idx = None
        for r_i, row in enumerate(grid):
            if _is_probable_data_row([cell.text for cell in row]):
                first_data_idx = r_i
                break

        if first_data_idx is None:
            # All-header or Nil table
            header_rows = grid
            data_rows: list[list[CellInfo]] = []
        else:
            header_rows = grid[:first_data_idx]
            data_rows = grid[first_data_idx:]

        headers, data_rows = _merge_shifted_complementary_columns(header_rows, data_rows)
        n_cols = len(headers)

        # Carry forward headers from previous table on previous page if this table has 0 header rows
        # (classic multi-page continuation table like TCS Schedule p2-p5)
        if not header_rows and results:
            prev_tbl = results[-1]
            if prev_tbl.page in (page, page - 1) and len(prev_tbl.headers) == n_cols:
                headers = list(prev_tbl.headers)

        results.append(
            ReconstructedTable(
                doc_id=doc_id,
                doc_name=doc_name,
                doc_role=doc_role,
                page=page,
                table_idx=t_idx,
                y_top=y_top,
                heading_context=" | ".join(running_headings),
                headers=headers,
                header_row_count=len(header_rows),
                rows=data_rows,
            )
        )

    return results


def reconstruct_excel_sheets(
    store: CanonicalStore,
    doc: dict[str, Any],
) -> dict[str, dict[int, dict[int, CellInfo]]]:
    """Reconstruct sparse Excel sheets as {sheet: {row_idx: {col_idx: CellInfo}}}."""
    doc_id = doc["doc_id"]
    sheets: dict[str, dict[int, dict[int, CellInfo]]] = defaultdict(lambda: defaultdict(dict))
    for row in store.conn.execute(
        """
        SELECT sheet, row_idx, col_idx, cell_ref, locator, raw_text, method, confidence
        FROM elements
        WHERE doc_id = ? AND element_type = 'excel_cell'
        ORDER BY sheet, row_idx, col_idx
        """,
        (doc_id,),
    ).fetchall():
        sh = str(row["sheet"])
        r = int(row["row_idx"])
        c = int(row["col_idx"])
        sheets[sh][r][c] = CellInfo(
            text=str(row["raw_text"]).strip(),
            bbox=None,
            locator=row["locator"],
            page=None,
            sheet=sh,
            cell_ref=row["cell_ref"],
            method=row["method"],
            confidence=float(row["confidence"]),
            row_idx=r,
            col_idx=c,
        )
    return sheets


def safe_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip().replace(",", "")
    if not s or s.lower() in {"-", "--", "—", "nil", "n/a", "na"} or s.startswith("#"):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def looks_like_chainage_cell(val: str) -> bool:
    if not val:
        return False
    res = parse_chainage(val)
    return res.ok
