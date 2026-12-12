"""Core Pydantic schemas for DPR-Sentinel.

Enforces the Findings Schema v1.0 contract from docs/DESIGN.md Section 7 and
Hard Rules 1, 2, 6, and 8.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"
MACHINE_BANNER = "Machine-generated — for review by the officer"

Severity = Literal["Critical", "Major", "Minor", "Advisory"]
ReviewStatus = Literal["pending", "accepted", "rejected", "edited"]
ChainageBasis = Literal["design", "existing", "unknown"]


class EvidenceRecord(BaseModel):
    """Single source-traceable evidence item attached to a finding (Hard Rule 1)."""

    doc_id: str = Field(..., min_length=1)
    doc_name: str = Field(..., min_length=1)
    page: int | str | None = None
    sheet: str | None = None
    cell: str | None = None
    locator: str = Field(..., min_length=1)
    bbox: list[float] | None = None
    field: str = Field(..., min_length=1)
    extracted_value: Any
    raw_text: str
    extraction_method: str = Field(..., min_length=1)
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("bbox")
    @classmethod
    def _validate_bbox(cls, v: list[float] | None) -> list[float] | None:
        if v is not None and len(v) != 4:
            raise ValueError("bbox must contain exactly 4 coordinates [x0, y0, x1, y1]")
        return v

    @model_validator(mode="after")
    def _require_page_or_sheet(self) -> EvidenceRecord:
        if self.page is None and not (self.sheet or self.cell):
            raise ValueError("EvidenceRecord requires either 'page' or 'sheet'/'cell'")
        return self


class RequirementRef(BaseModel):
    """Source standard/clause metadata (mandatory for GD rules per Hard Rule 2)."""

    source: str = ""
    clause: str = ""
    verified_by_expert: bool = False


class ReviewState(BaseModel):
    """Officer review state (Hard Rule 6)."""

    status: ReviewStatus = "pending"
    officer_comment: str = ""
    reviewed_by: str = ""
    reviewed_at: datetime | None = None


class Finding(BaseModel):
    """Findings Schema v1.0 contract (docs/DESIGN.md Section 7).

    Hard Rules enforced at construction time:
    - Rule 1: len(evidence) >= 1
    - Rule 2: GD rules must specify non-empty requirement.source and requirement.clause
    - Rule 6: machine_generated is always True; review.status defaults to 'pending'
    - Rule 8: schema_version pinned to '1.0'
    """

    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: str = Field(..., min_length=1)
    rule_id: str = Field(..., min_length=1)
    rule_pack_version: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    severity: Severity
    title: str = Field(..., min_length=1)
    statement: str = Field(..., min_length=1)
    evidence: list[EvidenceRecord] = Field(..., min_length=1)
    requirement: RequirementRef = Field(default_factory=RequirementRef)
    computed: dict[str, Any] = Field(default_factory=dict)
    suggested_action: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_verification: bool = False
    machine_generated: Literal[True] = True
    text_source: Literal["template", "llm_reworded"] = "template"
    review: ReviewState = Field(default_factory=ReviewState)

    @model_validator(mode="after")
    def _enforce_contract(self) -> Finding:
        if len(self.evidence) < 1:
            raise ValueError("Hard Rule 1 violation: finding must carry at least one evidence item")
        if self.rule_id.upper().startswith("GD-"):
            if not self.requirement.source.strip() or not self.requirement.clause.strip():
                raise ValueError(
                    "Hard Rule 2 violation: GD findings must include non-empty requirement.source and clause"
                )
        return self


class ProvenanceElement(BaseModel):
    """Ingested text block, table cell, or Excel cell stored in the canonical DB."""

    element_id: str
    doc_id: str
    doc_name: str
    element_type: Literal["text_block", "table_cell", "excel_cell", "image_only_page"]
    page: int | None = None
    sheet: str | None = None
    row_idx: int | None = None
    col_idx: int | None = None
    table_idx: int | None = None
    cell_ref: str | None = None
    locator: str
    bbox: list[float] | None = None
    raw_text: str
    method: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentRecord(BaseModel):
    """Ingested source document metadata."""

    doc_id: str
    doc_name: str
    rel_path: str
    abs_path: str
    ext: str
    role: str
    size_bytes: int
    page_count: int
    digital_pages: int
    scanned_pages: int
    is_cad_drawing: bool = False
    sha256: str


class ExtractionIssue(BaseModel):
    """Non-silently-dropped extraction or ingestion issue (Hard Rule 7)."""

    doc_id: str
    doc_name: str
    page: int | str | None = None
    locator: str = ""
    issue_type: str
    message: str
    severity: Severity = "Advisory"
    details: dict[str, Any] = Field(default_factory=dict)
