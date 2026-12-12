"""Export findings to JSON (v1.0 schema) and XLSX review reports (Hard Rule 6 banner)."""

from __future__ import annotations

import json
import pathlib
from collections import Counter

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from dprsentinel.schemas import MACHINE_BANNER, SCHEMA_VERSION, Finding


def export_findings_json(
    findings: list[Finding],
    out_path: pathlib.Path | str,
    *,
    llm_mode: str = "none",
    rule_pack_version: str = "0.1.0",
) -> pathlib.Path:
    dest = pathlib.Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "banner": MACHINE_BANNER,
        "schema_version": SCHEMA_VERSION,
        "rule_pack_version": rule_pack_version,
        "llm_mode": llm_mode,
        "total_findings": len(findings),
        "findings": [f.model_dump(mode="json") for f in findings],
    }
    dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return dest


def _fmt_ev(f: Finding, idx: int) -> str:
    if idx >= len(f.evidence):
        return ""
    e = f.evidence[idx]
    loc = f"p.{e.page}" if e.page is not None else f"{e.sheet}!{e.cell or ''}"
    return f"[{e.doc_id}] {e.doc_name} ({loc} | {e.locator}): {e.extracted_value} (raw: {e.raw_text[:80]})"


def export_findings_xlsx(
    findings: list[Finding],
    out_path: pathlib.Path | str,
    *,
    llm_mode: str = "none",
    rule_pack_version: str = "0.1.0",
) -> pathlib.Path:
    dest = pathlib.Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()

    # Sheet 1: Summary
    ws_sum = wb.active
    ws_sum.title = "Summary"
    banner_fill = PatternFill("solid", fgColor="FEF3C7")
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    hdr_font = Font(color="FFFFFF", bold=True)

    ws_sum["A1"] = MACHINE_BANNER
    ws_sum["A1"].font = Font(bold=True, size=12, color="92400E")
    ws_sum["A1"].fill = banner_fill
    ws_sum.merge_cells("A1:D1")

    ws_sum.append([])
    ws_sum.append(["Metric", "Value"])
    for cell in ws_sum[3]:
        cell.fill = hdr_fill
        cell.font = hdr_font

    sev_counts = Counter(f.severity for f in findings)
    cat_counts = Counter(f.category for f in findings)
    rev_counts = Counter(f.review.status for f in findings)

    meta_rows = [
        ("Schema Version", SCHEMA_VERSION),
        ("Rule Pack Version", rule_pack_version),
        ("LLM Mode", llm_mode),
        ("Total Findings", len(findings)),
        ("Critical", sev_counts.get("Critical", 0)),
        ("Major", sev_counts.get("Major", 0)),
        ("Minor", sev_counts.get("Minor", 0)),
        ("Advisory", sev_counts.get("Advisory", 0)),
        ("Review: Pending", rev_counts.get("pending", 0)),
        ("Review: Accepted", rev_counts.get("accepted", 0)),
        ("Review: Rejected", rev_counts.get("rejected", 0)),
        ("Review: Edited", rev_counts.get("edited", 0)),
    ]
    for k, v in meta_rows:
        ws_sum.append([k, v])

    ws_sum.append([])
    ws_sum.append(["Category", "Count"])
    for cell in ws_sum[ws_sum.max_row]:
        cell.fill = hdr_fill
        cell.font = hdr_font
    for cat, cnt in sorted(cat_counts.items()):
        ws_sum.append([cat, cnt])

    ws_sum.column_dimensions["A"].width = 32
    ws_sum.column_dimensions["B"].width = 24

    # Sheet 2: Findings
    ws = wb.create_sheet("Findings")
    ws["A1"] = MACHINE_BANNER
    ws["A1"].font = Font(bold=True, size=12, color="92400E")
    ws["A1"].fill = banner_fill
    ws.merge_cells("A1:R1")

    headers = [
        "ID",
        "Severity",
        "Rule ID",
        "Category",
        "Title",
        "Statement",
        "Evidence 1",
        "Evidence 2",
        "Requirement Source",
        "Requirement Clause",
        "Expert Verified",
        "Computed",
        "Suggested Action",
        "Confidence",
        "Needs Verification",
        "Review Status",
        "Officer Comment",
        "Reviewed By / At",
    ]
    ws.append(headers)
    for cell in ws[2]:
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    sev_fills = {
        "Critical": PatternFill("solid", fgColor="FEE2E2"),
        "Major": PatternFill("solid", fgColor="FFEDD5"),
        "Minor": PatternFill("solid", fgColor="FEF9C3"),
        "Advisory": PatternFill("solid", fgColor="E0F2FE"),
    }

    for f in findings:
        rev_meta = (
            f"{f.review.reviewed_by} ({f.review.reviewed_at.isoformat()})"
            if f.review.reviewed_at
            else f.review.reviewed_by
        )
        ws.append(
            [
                f.id,
                f.severity,
                f.rule_id,
                f.category,
                f.title,
                f.statement,
                _fmt_ev(f, 0),
                _fmt_ev(f, 1),
                f.requirement.source,
                f.requirement.clause,
                "Yes" if f.requirement.verified_by_expert else "No (awaiting expert verification)",
                json.dumps(f.computed, ensure_ascii=False),
                f.suggested_action,
                f.confidence,
                "Yes" if f.needs_verification else "No",
                f.review.status,
                f.review.officer_comment,
                rev_meta,
            ]
        )
        r_num = ws.max_row
        if f.severity in sev_fills:
            ws.cell(r_num, 2).fill = sev_fills[f.severity]

    widths = [14, 12, 10, 26, 40, 55, 45, 45, 28, 30, 24, 30, 42, 12, 16, 14, 30, 26]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w
    ws.freeze_panes = "A3"

    wb.save(dest)
    wb.close()
    return dest
