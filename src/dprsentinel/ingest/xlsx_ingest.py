"""Excel (.xlsx) ingestion with exact sheet/cell provenance and formula-error surfacing (M1)."""

from __future__ import annotations

import hashlib
import pathlib
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter

from dprsentinel.schemas import DocumentRecord, ExtractionIssue, ProvenanceElement

_EXCEL_ERRORS = {"#REF!", "#VALUE!", "#N/A", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"}


def _sha256_file(path: pathlib.Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def ingest_xlsx(
    path: pathlib.Path,
    *,
    doc_id: str,
    rel_path: str,
    role: str,
    profile: dict[str, Any],
) -> tuple[DocumentRecord, list[ProvenanceElement], list[ExtractionIssue]]:
    """Ingest an Excel workbook into cell-level provenance records (read-only)."""
    ing_cfg = profile.get("ingestion", {})
    max_empty = int(ing_cfg.get("excel_max_consecutive_empty_rows", 50))
    max_rows = int(ing_cfg.get("excel_max_rows_per_sheet", 15000))

    doc_name = path.name
    size_bytes = path.stat().st_size
    file_hash = _sha256_file(path)

    elements: list[ProvenanceElement] = []
    issues: list[ExtractionIssue] = []

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet_names = list(wb.sheetnames)
    try:
        for s_idx, sheet_name in enumerate(sheet_names):
            ws = wb[sheet_name]
            consecutive_empty = 0
            error_cells_in_sheet = 0
            truncated = False

            for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if r_idx > max_rows:
                    truncated = True
                    break
                non_empty_found = False
                for c_idx, val in enumerate(row, start=1):
                    if val is None:
                        continue
                    raw_text = str(val).strip()
                    if raw_text == "":
                        continue
                    non_empty_found = True
                    col_letter = get_column_letter(c_idx)
                    cell_ref = f"{col_letter}{r_idx}"
                    is_err = raw_text.upper() in _EXCEL_ERRORS
                    if is_err:
                        error_cells_in_sheet += 1

                    elements.append(
                        ProvenanceElement(
                            element_id=f"{doc_id}:s{s_idx}:r{r_idx}:c{c_idx}",
                            doc_id=doc_id,
                            doc_name=doc_name,
                            element_type="excel_cell",
                            sheet=sheet_name,
                            row_idx=r_idx,
                            col_idx=c_idx,
                            cell_ref=cell_ref,
                            locator=f"Sheet '{sheet_name}', cell {cell_ref}",
                            bbox=None,
                            raw_text=raw_text,
                            method="openpyxl_cell",
                            confidence=0.0 if is_err else 1.0,
                            metadata={
                                "value_type": type(val).__name__,
                                "is_excel_error": is_err,
                            },
                        )
                    )
                if non_empty_found:
                    consecutive_empty = 0
                else:
                    consecutive_empty += 1
                    if consecutive_empty >= max_empty:
                        break

            if error_cells_in_sheet > 0:
                issues.append(
                    ExtractionIssue(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        page=sheet_name,
                        locator=f"Sheet '{sheet_name}'",
                        issue_type="excel_formula_error",
                        message=f"Sheet '{sheet_name}' contains {error_cells_in_sheet} Excel formula error cell(s) (#REF!/#VALUE!/#N/A).",
                        severity="Major",
                        details={"sheet": sheet_name, "error_count": error_cells_in_sheet},
                    )
                )
            if truncated:
                issues.append(
                    ExtractionIssue(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        page=sheet_name,
                        locator=f"Sheet '{sheet_name}'",
                        issue_type="excel_sheet_row_cap",
                        message=f"Sheet '{sheet_name}' exceeded {max_rows} rows and was capped at row {max_rows}.",
                        severity="Advisory",
                        details={"sheet": sheet_name, "max_rows": max_rows},
                    )
                )
    finally:
        wb.close()

    record = DocumentRecord(
        doc_id=doc_id,
        doc_name=doc_name,
        rel_path=rel_path,
        abs_path=str(path.resolve()),
        ext=".xlsx",
        role=role,
        size_bytes=size_bytes,
        page_count=len(sheet_names),
        digital_pages=len(sheet_names),
        scanned_pages=0,
        is_cad_drawing=False,
        sha256=file_hash,
    )
    return record, elements, issues
