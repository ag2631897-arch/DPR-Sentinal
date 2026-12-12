"""Canonical SQLite store for DPR-Sentinel (docs/DESIGN.md Section 3)."""

from __future__ import annotations

import json
import pathlib
import sqlite3
from datetime import UTC, datetime
from typing import Any

from dprsentinel.schemas import (
    DocumentRecord,
    ExtractionIssue,
    Finding,
    ProvenanceElement,
)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    doc_name TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    abs_path TEXT NOT NULL,
    ext TEXT NOT NULL,
    role TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    digital_pages INTEGER NOT NULL,
    scanned_pages INTEGER NOT NULL,
    is_cad_drawing INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS elements (
    element_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_name TEXT NOT NULL,
    element_type TEXT NOT NULL,
    page INTEGER,
    sheet TEXT,
    row_idx INTEGER,
    col_idx INTEGER,
    table_idx INTEGER,
    cell_ref TEXT,
    locator TEXT NOT NULL,
    bbox_json TEXT,
    raw_text TEXT NOT NULL,
    method TEXT NOT NULL,
    confidence REAL NOT NULL,
    metadata_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_elements_doc_page ON elements(doc_id, page);
CREATE INDEX IF NOT EXISTS idx_elements_doc_sheet ON elements(doc_id, sheet);
CREATE INDEX IF NOT EXISTS idx_elements_doc_type ON elements(doc_id, element_type);

CREATE TABLE IF NOT EXISTS structures (
    structure_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_role TEXT NOT NULL,
    source_section TEXT NOT NULL,
    serial_no TEXT,
    structure_type TEXT NOT NULL,
    structure_family TEXT NOT NULL,
    raw_type TEXT NOT NULL,
    chainage_m REAL,
    chainage_end_m REAL,
    chainage_basis TEXT NOT NULL DEFAULT 'unknown',
    raw_chainage TEXT NOT NULL,
    span_arrangement TEXT,
    span_count INTEGER,
    total_span_m REAL,
    max_span_m REAL,
    length_m REAL,
    width_m REAL,
    vertical_clearance_m REAL,
    horizontal_clearance_m REAL,
    skew_deg REAL,
    proposal TEXT,
    drawing_ref TEXT,
    cost_amount REAL,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_structures_doc ON structures(doc_id);
CREATE INDEX IF NOT EXISTS idx_structures_basis_ch ON structures(chainage_basis, chainage_m);

CREATE TABLE IF NOT EXISTS structure_summaries (
    summary_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_role TEXT NOT NULL,
    source_section TEXT NOT NULL,
    structure_type TEXT NOT NULL,
    raw_type TEXT NOT NULL,
    stated_count INTEGER NOT NULL,
    retain_count INTEGER,
    widening_count INTEGER,
    reconstruction_count INTEGER,
    new_count INTEGER,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS project_params (
    param_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_role TEXT NOT NULL,
    source_section TEXT NOT NULL,
    param_name TEXT NOT NULL,
    value_num REAL,
    value_text TEXT,
    unit TEXT,
    raw_text TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_params_name ON project_params(param_name);

CREATE TABLE IF NOT EXISTS boq_items (
    boq_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    sheet TEXT NOT NULL,
    row_idx INTEGER NOT NULL,
    item_kind TEXT NOT NULL, -- 'line_item', 'subtotal', 'recap_item', 'excel_error'
    item_code TEXT,
    sr_no TEXT,
    description TEXT NOT NULL,
    unit TEXT,
    canonical_unit TEXT,
    quantity REAL,
    rate REAL,
    amount REAL,
    location TEXT,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_boq_sheet ON boq_items(doc_id, sheet);

CREATE TABLE IF NOT EXISTS tcs_sections (
    tcs_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_role TEXT NOT NULL,
    source_section TEXT NOT NULL,
    sr_no TEXT,
    start_m REAL,
    end_m REAL,
    stated_length_m REAL,
    chainage_basis TEXT NOT NULL DEFAULT 'design',
    tcs_code TEXT,
    description TEXT,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS alignment_curves (
    curve_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    sheet TEXT NOT NULL,
    curve_kind TEXT NOT NULL, -- 'horizontal', 'vertical', 'speed_deviation'
    curve_name TEXT,
    start_m REAL,
    end_m REAL,
    station_m REAL,
    radius_m REAL,
    transition_m REAL,
    superelevation_pct REAL,
    design_speed_kmph REAL,
    grade_in REAL,
    grade_out REAL,
    k_value REAL,
    profile_curve_type TEXT,
    sight_distance_type TEXT,
    stated_length_m REAL,
    evidence_json TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_confidence REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    match_id TEXT PRIMARY KEY,
    source_a TEXT NOT NULL,
    source_b TEXT NOT NULL,
    structure_id_a TEXT,
    structure_id_b TEXT,
    status TEXT NOT NULL, -- 'matched', 'ambiguous', 'unmatched_a', 'unmatched_b'
    score REAL NOT NULL,
    chainage_score REAL,
    type_score REAL,
    dimension_score REAL,
    id_score REAL,
    delta_chainage_m REAL,
    details_json TEXT
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    rule_id TEXT NOT NULL,
    rule_pack_version TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    statement TEXT NOT NULL,
    confidence REAL NOT NULL,
    needs_verification INTEGER NOT NULL,
    machine_generated INTEGER NOT NULL DEFAULT 1,
    text_source TEXT NOT NULL DEFAULT 'template',
    payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    finding_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    officer_comment TEXT NOT NULL DEFAULT '',
    reviewed_by TEXT NOT NULL DEFAULT '',
    reviewed_at TEXT
);

CREATE TABLE IF NOT EXISTS rule_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    rule_pack_version TEXT NOT NULL,
    llm_mode TEXT NOT NULL,
    documents_count INTEGER NOT NULL DEFAULT 0,
    findings_count INTEGER NOT NULL DEFAULT 0,
    stats_json TEXT
);

CREATE TABLE IF NOT EXISTS extraction_issues (
    issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL,
    doc_name TEXT NOT NULL,
    page TEXT,
    locator TEXT,
    issue_type TEXT NOT NULL,
    message TEXT NOT NULL,
    severity TEXT NOT NULL,
    details_json TEXT
);
"""


class CanonicalStore:
    """SQLite canonical store backing ingestion, extraction, matching, validation, and UI."""

    def __init__(self, db_path: pathlib.Path | str) -> None:
        self.db_path = pathlib.Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    def init_schema(self) -> None:
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> CanonicalStore:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def reset_ingestion_tables(self) -> None:
        """Clear pipeline tables for an idempotent re-run while preserving officer reviews."""
        tables = [
            "findings",
            "matches",
            "alignment_curves",
            "tcs_sections",
            "boq_items",
            "project_params",
            "structure_summaries",
            "structures",
            "elements",
            "extraction_issues",
            "documents",
        ]
        cur = self.conn.cursor()
        for tbl in tables:
            cur.execute(f"DELETE FROM {tbl}")
        self.conn.commit()

    def insert_document(self, doc: DocumentRecord) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO documents (
                doc_id, doc_name, rel_path, abs_path, ext, role, size_bytes,
                page_count, digital_pages, scanned_pages, is_cad_drawing, sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.doc_id,
                doc.doc_name,
                doc.rel_path,
                doc.abs_path,
                doc.ext,
                doc.role,
                doc.size_bytes,
                doc.page_count,
                doc.digital_pages,
                doc.scanned_pages,
                1 if doc.is_cad_drawing else 0,
                doc.sha256,
            ),
        )
        self.conn.commit()

    def insert_elements(self, elements: list[ProvenanceElement]) -> None:
        if not elements:
            return
        rows = [
            (
                el.element_id,
                el.doc_id,
                el.doc_name,
                el.element_type,
                el.page,
                el.sheet,
                el.row_idx,
                el.col_idx,
                el.table_idx,
                el.cell_ref,
                el.locator,
                json.dumps(el.bbox) if el.bbox is not None else None,
                el.raw_text,
                el.method,
                el.confidence,
                json.dumps(el.metadata, ensure_ascii=False) if el.metadata else None,
            )
            for el in elements
        ]
        self.conn.executemany(
            """
            INSERT OR REPLACE INTO elements (
                element_id, doc_id, doc_name, element_type, page, sheet,
                row_idx, col_idx, table_idx, cell_ref, locator, bbox_json,
                raw_text, method, confidence, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.commit()

    def insert_extraction_issues(self, issues: list[ExtractionIssue]) -> None:
        if not issues:
            return
        rows = [
            (
                iss.doc_id,
                iss.doc_name,
                str(iss.page) if iss.page is not None else None,
                iss.locator,
                iss.issue_type,
                iss.message,
                iss.severity,
                json.dumps(iss.details, ensure_ascii=False),
            )
            for iss in issues
        ]
        self.conn.executemany(
            """
            INSERT INTO extraction_issues (
                doc_id, doc_name, page, locator, issue_type, message, severity, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.commit()

    def insert_structures(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "structure_id", "doc_id", "doc_role", "source_section", "serial_no",
            "structure_type", "structure_family", "raw_type", "chainage_m", "chainage_end_m",
            "chainage_basis", "raw_chainage", "span_arrangement", "span_count", "total_span_m",
            "max_span_m", "length_m", "width_m", "vertical_clearance_m", "horizontal_clearance_m",
            "skew_deg", "proposal", "drawing_ref", "cost_amount", "evidence_json",
            "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO structures ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_structure_summaries(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "summary_id", "doc_id", "doc_role", "source_section", "structure_type", "raw_type",
            "stated_count", "retain_count", "widening_count", "reconstruction_count", "new_count",
            "evidence_json", "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO structure_summaries ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_project_params(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "param_id", "doc_id", "doc_role", "source_section", "param_name",
            "value_num", "value_text", "unit", "raw_text", "evidence_json",
            "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO project_params ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_boq_items(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "boq_id", "doc_id", "sheet", "row_idx", "item_kind", "item_code", "sr_no",
            "description", "unit", "canonical_unit", "quantity", "rate", "amount",
            "location", "evidence_json", "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO boq_items ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_tcs_sections(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "tcs_id", "doc_id", "doc_role", "source_section", "sr_no", "start_m", "end_m",
            "stated_length_m", "chainage_basis", "tcs_code", "description", "evidence_json",
            "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO tcs_sections ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_alignment_curves(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "curve_id", "doc_id", "sheet", "curve_kind", "curve_name", "start_m", "end_m",
            "station_m", "radius_m", "transition_m", "superelevation_pct", "design_speed_kmph",
            "grade_in", "grade_out", "k_value", "profile_curve_type", "sight_distance_type",
            "stated_length_m", "evidence_json", "extraction_method", "extraction_confidence",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO alignment_curves ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def insert_matches(self, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        cols = [
            "match_id", "source_a", "source_b", "structure_id_a", "structure_id_b",
            "status", "score", "chainage_score", "type_score", "dimension_score",
            "id_score", "delta_chainage_m", "details_json",
        ]
        placeholders = ",".join("?" for _ in cols)
        rows = [tuple(rec.get(c) for c in cols) for rec in records]
        self.conn.executemany(
            f"INSERT OR REPLACE INTO matches ({','.join(cols)}) VALUES ({placeholders})",
            rows,
        )
        self.conn.commit()

    def save_findings(self, findings: list[Finding]) -> None:
        self.conn.execute("DELETE FROM findings")
        rows = []
        for f in findings:
            # Merge any saved officer review state
            rev_row = self.conn.execute(
                "SELECT status, officer_comment, reviewed_by, reviewed_at FROM reviews WHERE finding_id = ?",
                (f.id,),
            ).fetchone()
            if rev_row is not None:
                f.review.status = rev_row["status"]
                f.review.officer_comment = rev_row["officer_comment"]
                f.review.reviewed_by = rev_row["reviewed_by"]
                if rev_row["reviewed_at"]:
                    f.review.reviewed_at = datetime.fromisoformat(rev_row["reviewed_at"])
            rows.append(
                (
                    f.id,
                    f.rule_id,
                    f.rule_pack_version,
                    f.category,
                    f.severity,
                    f.title,
                    f.statement,
                    f.confidence,
                    1 if f.needs_verification else 0,
                    1,
                    f.text_source,
                    f.model_dump_json(),
                )
            )
        self.conn.executemany(
            """
            INSERT OR REPLACE INTO findings (
                id, rule_id, rule_pack_version, category, severity, title, statement,
                confidence, needs_verification, machine_generated, text_source, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.commit()

    def load_findings(self) -> list[Finding]:
        rows = self.conn.execute("SELECT payload_json FROM findings ORDER BY id").fetchall()
        findings = [Finding.model_validate_json(r["payload_json"]) for r in rows]
        rev_map = {
            r["finding_id"]: r
            for r in self.conn.execute("SELECT * FROM reviews").fetchall()
        }
        for f in findings:
            if f.id in rev_map:
                r = rev_map[f.id]
                f.review.status = r["status"]
                f.review.officer_comment = r["officer_comment"]
                f.review.reviewed_by = r["reviewed_by"]
                f.review.reviewed_at = (
                    datetime.fromisoformat(r["reviewed_at"]) if r["reviewed_at"] else None
                )
        return findings

    def update_review(
        self,
        finding_id: str,
        status: str,
        officer_comment: str = "",
        reviewed_by: str = "NHAI Officer",
    ) -> None:
        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO reviews (finding_id, status, officer_comment, reviewed_by, reviewed_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (finding_id, status, officer_comment, reviewed_by, now),
        )
        # Keep findings.payload_json synchronized too
        row = self.conn.execute("SELECT payload_json FROM findings WHERE id = ?", (finding_id,)).fetchone()
        if row is not None:
            f = Finding.model_validate_json(row["payload_json"])
            f.review.status = status  # type: ignore[assignment]
            f.review.officer_comment = officer_comment
            f.review.reviewed_by = reviewed_by
            f.review.reviewed_at = datetime.fromisoformat(now)
            self.conn.execute(
                "UPDATE findings SET payload_json = ? WHERE id = ?",
                (f.model_dump_json(), finding_id),
            )
        self.conn.commit()

    def record_rule_run(
        self,
        run_id: str,
        rule_pack_version: str,
        llm_mode: str,
        documents_count: int,
        findings_count: int,
        stats: dict[str, Any],
    ) -> None:
        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO rule_runs (
                run_id, started_at, finished_at, rule_pack_version, llm_mode,
                documents_count, findings_count, stats_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                now,
                now,
                rule_pack_version,
                llm_mode,
                documents_count,
                findings_count,
                json.dumps(stats, ensure_ascii=False),
            ),
        )
        self.conn.commit()

    def get_documents(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM documents ORDER BY doc_id").fetchall()]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def get_elements(
        self,
        doc_id: str | None = None,
        element_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if doc_id is not None:
            clauses.append("doc_id = ?")
            params.append(doc_id)
        if element_type is not None:
            clauses.append("element_type = ?")
            params.append(element_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM elements {where} ORDER BY doc_id, page, sheet, table_idx, row_idx, col_idx"
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def fetch_all(self, table: str) -> list[dict[str, Any]]:
        allowed = {
            "documents", "elements", "structures", "structure_summaries",
            "project_params", "boq_items", "tcs_sections", "alignment_curves",
            "matches", "findings", "reviews", "rule_runs", "extraction_issues",
        }
        if table not in allowed:
            raise ValueError(f"Unknown table: {table}")
        return [dict(r) for r in self.conn.execute(f"SELECT * FROM {table}").fetchall()]

    def table_counts(self) -> dict[str, int]:
        tables = [
            "documents", "elements", "structures", "structure_summaries",
            "project_params", "boq_items", "tcs_sections", "alignment_curves",
            "matches", "findings", "extraction_issues",
        ]
        return {
            t: int(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
            for t in tables
        }
