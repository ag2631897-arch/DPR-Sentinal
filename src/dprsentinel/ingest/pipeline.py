"""End-to-end document discovery and ingestion orchestrator (M1)."""

from __future__ import annotations

import json
import pathlib
import time
from typing import Any

from dprsentinel.config import load_profile
from dprsentinel.ingest.pdf_ingest import ingest_pdf
from dprsentinel.ingest.xlsx_ingest import ingest_xlsx
from dprsentinel.schemas import DocumentRecord, ExtractionIssue
from dprsentinel.store.db import CanonicalStore


def classify_document_role(rel_path: str, profile: dict[str, Any]) -> str:
    """Assign a generic highway DPR role based on profile patterns (no hardcoded filenames)."""
    lower = rel_path.lower().replace("_", " ").replace("-", " ")
    roles_cfg: dict[str, list[str]] = profile.get("document_classification", {}).get("roles", {})
    for role_name, keywords in roles_cfg.items():
        for kw in keywords:
            if kw.lower().replace("-", " ") in lower:
                return role_name
    return "other"


def discover_source_files(data_dir: pathlib.Path, profile: dict[str, Any]) -> list[pathlib.Path]:
    """Discover supported DPR files deterministically under data_dir."""
    supported = set(ext.lower() for ext in profile.get("ingestion", {}).get("supported_extensions", [".pdf", ".xlsx"]))
    scan_root = data_dir / "unpacked" if (data_dir / "unpacked").is_dir() else data_dir
    files = [
        p
        for p in scan_root.rglob("*")
        if p.is_file() and p.suffix.lower() in supported and not p.name.startswith("~$")
    ]
    files.sort(key=lambda p: p.relative_to(scan_root).as_posix().lower())
    return files


def ingest_directory(
    data_dir: pathlib.Path | str,
    store: CanonicalStore,
    *,
    out_dir: pathlib.Path | str = "out",
    profile_name: str = "default",
    extract_tables: bool = True,
) -> dict[str, Any]:
    """Ingest all supported files from data_dir into CanonicalStore and emit extraction_report.json."""
    t0 = time.perf_counter()
    data_path = pathlib.Path(data_dir)
    out_path = pathlib.Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    profile = load_profile(profile_name)

    store.reset_ingestion_tables()

    files = discover_source_files(data_path, profile)
    scan_root = data_path / "unpacked" if (data_path / "unpacked").is_dir() else data_path

    docs: list[DocumentRecord] = []
    all_issues: list[ExtractionIssue] = []
    total_elements = 0
    total_pages = 0

    table_roles = set(
        profile.get("ingestion", {}).get(
            "table_extraction_roles",
            ["schedule_a", "schedule_b", "schedule_c", "schedule_d", "tcs_schedule", "main_report", "other"],
        )
    )

    for idx, fpath in enumerate(files, start=1):
        doc_id = f"D{idx:02d}"
        rel_path = fpath.relative_to(scan_root).as_posix()
        role = classify_document_role(rel_path, profile)
        ext = fpath.suffix.lower()

        if ext == ".pdf":
            doc_rec, elements, issues = ingest_pdf(
                fpath,
                doc_id=doc_id,
                rel_path=rel_path,
                role=role,
                profile=profile,
                extract_tables=extract_tables and (role in table_roles),
            )
        elif ext == ".xlsx":
            doc_rec, elements, issues = ingest_xlsx(
                fpath,
                doc_id=doc_id,
                rel_path=rel_path,
                role=role,
                profile=profile,
            )
        else:
            continue

        store.insert_document(doc_rec)
        store.insert_elements(elements)
        store.insert_extraction_issues(issues)

        docs.append(doc_rec)
        all_issues.extend(issues)
        total_elements += len(elements)
        total_pages += doc_rec.page_count

    elapsed_sec = max(0.001, time.perf_counter() - t0)
    pages_per_min = round((total_pages / elapsed_sec) * 60.0, 2)

    report = {
        "profile": profile_name,
        "data_dir": str(data_path),
        "documents_ingested": len(docs),
        "total_pages_or_sheets": total_pages,
        "total_elements": total_elements,
        "elapsed_seconds": round(elapsed_sec, 3),
        "throughput_pages_per_min": pages_per_min,
        "documents": [d.model_dump() for d in docs],
        "issues_count": len(all_issues),
        "issues": [iss.model_dump() for iss in all_issues],
    }

    report_path = out_path / "extraction_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
