"""Schema contract tests (Findings Schema v1.0 and Hard Rules 1, 2, 6, 8)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dprsentinel.schemas import EvidenceRecord, Finding, RequirementRef


def _sample_evidence() -> EvidenceRecord:
    return EvidenceRecord(
        doc_id="D01",
        doc_name="Schedule B.pdf",
        page=11,
        locator="Page 11, Table 1, row 2, col 2",
        bbox=[72.0, 200.0, 180.0, 220.0],
        field="chainage",
        extracted_value="130+250",
        raw_text="130+250",
        extraction_method="pdfplumber_table",
        extraction_confidence=0.96,
    )


def test_finding_requires_at_least_one_evidence() -> None:
    with pytest.raises(ValidationError):
        Finding(
            id="OBS-000001",
            rule_id="XD-003",
            rule_pack_version="0.1.0",
            category="cross_document_consistency",
            severity="Minor",
            title="Test",
            statement="Test statement",
            evidence=[],
            suggested_action="Verify",
            confidence=0.9,
        )


def test_gd_finding_requires_source_and_clause() -> None:
    with pytest.raises(ValidationError):
        Finding(
            id="OBS-000002",
            rule_id="GD-005",
            rule_pack_version="0.1.0",
            category="code_compliance",
            severity="Critical",
            title="Vertical clearance below minimum",
            statement="Clearance 4.5 m < 5.5 m",
            evidence=[_sample_evidence()],
            requirement=RequirementRef(source="", clause="", verified_by_expert=False),
            suggested_action="Increase clearance",
            confidence=0.95,
        )


def test_gd_finding_valid_with_source_and_clause() -> None:
    f = Finding(
        id="OBS-000003",
        rule_id="GD-005",
        rule_pack_version="0.1.0",
        category="code_compliance",
        severity="Critical",
        title="Vertical clearance below minimum",
        statement="Clearance 4.5 m < 5.5 m",
        evidence=[_sample_evidence()],
        requirement=RequirementRef(
            source="IRC:SP:84-2019",
            clause="Clause 2.10.2 (Schedule B 2.6.2)",
            verified_by_expert=False,
        ),
        suggested_action="Increase clearance",
        confidence=0.95,
    )
    assert f.machine_generated is True
    assert f.review.status == "pending"
    assert f.schema_version == "1.0"


def test_evidence_requires_page_or_sheet() -> None:
    with pytest.raises(ValidationError):
        EvidenceRecord(
            doc_id="D01",
            doc_name="doc.pdf",
            locator="somewhere",
            field="span",
            extracted_value="20",
            raw_text="20",
            extraction_method="table_parser",
        )


def test_evidence_bbox_must_have_four_coords() -> None:
    with pytest.raises(ValidationError):
        EvidenceRecord(
            doc_id="D01",
            doc_name="doc.pdf",
            page=1,
            locator="p1",
            bbox=[1.0, 2.0, 3.0],
            field="span",
            extracted_value="20",
            raw_text="20",
            extraction_method="table_parser",
        )
