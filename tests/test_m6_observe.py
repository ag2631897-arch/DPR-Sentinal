"""M6 Observation generator, grounding check, severity matrix, and exporter tests."""

from __future__ import annotations

import json
import pathlib

import openpyxl
import pytest
from pydantic import ValidationError

from dprsentinel.llm import LLMProvider
from dprsentinel.observe import (
    build_finding,
    check_grounding,
    export_findings_json,
    export_findings_xlsx,
)
from dprsentinel.schemas import MACHINE_BANNER, EvidenceRecord, Finding, RequirementRef
from dprsentinel.validate import RuleDefinition, RuleViolation


def _make_violation(confidence: float = 0.95) -> RuleViolation:
    rule = RuleDefinition(
        id="XD-004",
        family="XD",
        category="cross_document_consistency",
        description="Span mismatch",
        base_severity="Major",
        source="",
        clause="",
        verified=False,
        status="active",
    )
    ev1 = EvidenceRecord(
        doc_id="D01",
        doc_name="Schedule B.pdf",
        page=41,
        locator="Page 41, Table 3, row 4",
        bbox=[70.0, 200.0, 240.0, 220.0],
        field="span_arrangement",
        extracted_value="2x35",
        raw_text="2 x 35",
        extraction_method="pdfplumber_table",
        extraction_confidence=confidence,
    )
    ev2 = EvidenceRecord(
        doc_id="D06",
        doc_name="Cost Estimate.xlsx",
        sheet="Bridge",
        cell="E12",
        locator="Sheet 'Bridge', cell E12",
        field="span_arrangement",
        extracted_value="2x20",
        raw_text="2 x 20",
        extraction_method="openpyxl_structure_parser",
        extraction_confidence=confidence,
    )
    return RuleViolation(
        rule=rule,
        title="Span mismatch for major_bridge at 135+540: 2x35 vs 2x20",
        template_statement=(
            "For major_bridge at 135+540, span is 2x35 (70 m) in Schedule B.pdf (Page 41, Table 3, row 4) "
            "versus 2x20 (40 m) in Cost Estimate.xlsx (Sheet 'Bridge', cell E12), differing by 30 m."
        ),
        suggested_action="Reconcile span arrangement against GAD.",
        evidence=[ev1, ev2],
        computed={"chainage": "135+540", "span_a_m": 70.0, "span_b_m": 40.0, "delta": 30.0},
    )


def test_m6_grounding_accepts_grounded_text() -> None:
    v = _make_violation()
    res = check_grounding(v.template_statement, v.evidence, v.requirement, v.computed)
    assert res.ok is True
    assert res.ungrounded_tokens == []


def test_m6_grounding_rejects_unsupported_number_chainage_and_code() -> None:
    v = _make_violation()
    # Hallucinated number 999
    res_num = check_grounding(
        v.template_statement + " Estimated cost impact is 999 crore.",
        v.evidence,
        v.requirement,
        v.computed,
    )
    assert res_num.ok is False
    assert "999" in res_num.ungrounded_tokens

    # Hallucinated chainage 199+999
    res_ch = check_grounding(
        "At 199+999 span differs by 30 m.",
        v.evidence,
        v.requirement,
        v.computed,
    )
    assert res_ch.ok is False
    assert "199+999" in res_ch.ungrounded_tokens

    # Hallucinated IRC code not in evidence/requirement
    res_id = check_grounding(
        "Per IRC:SP:99-2099 span differs by 30 m.",
        v.evidence,
        v.requirement,
        v.computed,
    )
    assert res_id.ok is False
    assert any("IRC:SP:99-2099" in t for t in res_id.ungrounded_tokens)


def test_m6_llm_hallucination_rejected_falls_back_to_template() -> None:
    v = _make_violation()

    def _hallucinating_llm(template: str, _ctx: dict) -> str:
        return "Span at 135+540 differs by 45 m instead of 30 m."  # 45 is ungrounded!

    provider = LLMProvider(mode="local", reword_fn=_hallucinating_llm)
    finding = build_finding(v, finding_id="OBS-000001", rule_pack_version="0.1.0", llm_provider=provider)
    assert finding.text_source == "template"
    assert finding.statement == v.template_statement

    def _grounded_llm(template: str, _ctx: dict) -> str:
        return "Major bridge at 135+540 shows 70 m span in Schedule B.pdf vs 40 m in Cost Estimate.xlsx (delta 30 m)."

    provider_ok = LLMProvider(mode="local", reword_fn=_grounded_llm)
    finding_ok = build_finding(v, finding_id="OBS-000002", rule_pack_version="0.1.0", llm_provider=provider_ok)
    assert finding_ok.text_source == "llm_reworded"
    assert "delta 30 m" in finding_ok.statement


def test_m6_low_confidence_downgrades_to_advisory_with_needs_verification() -> None:
    v = _make_violation(confidence=0.45)
    finding = build_finding(v, finding_id="OBS-000003", rule_pack_version="0.1.0")
    assert finding.severity == "Advisory"
    assert finding.needs_verification is True
    assert finding.confidence == 0.45


def test_m6_schema_rejects_evidence_less_finding() -> None:
    with pytest.raises(ValidationError):
        Finding(
            id="OBS-000099",
            rule_id="XD-004",
            rule_pack_version="0.1.0",
            category="cross_document_consistency",
            severity="Major",
            title="No evidence",
            statement="Should fail",
            evidence=[],
            requirement=RequirementRef(),
            suggested_action="Fix",
            confidence=0.9,
        )


def test_m6_exports_json_and_xlsx_carry_machine_banner(tmp_path: pathlib.Path) -> None:
    f = build_finding(_make_violation(), finding_id="OBS-000001", rule_pack_version="0.1.0")

    json_path = export_findings_json([f], tmp_path / "findings.json")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["banner"] == MACHINE_BANNER
    assert data["total_findings"] == 1
    assert data["findings"][0]["machine_generated"] is True
    assert data["findings"][0]["review"]["status"] == "pending"

    xlsx_path = export_findings_xlsx([f], tmp_path / "findings.xlsx")
    wb = openpyxl.load_workbook(xlsx_path)
    assert wb["Summary"]["A1"].value == MACHINE_BANNER
    assert wb["Findings"]["A1"].value == MACHINE_BANNER
    assert wb["Findings"]["A3"].value == "OBS-000001"
    wb.close()
