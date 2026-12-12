"""Observation generator: severity grading, optional LLM rewording + grounding gate, and Finding v1.0 assembly (M6)."""

from __future__ import annotations

import logging
import pathlib
from datetime import UTC, datetime
from typing import Any

from dprsentinel.config import load_tolerances
from dprsentinel.llm import LLMProvider
from dprsentinel.observe.grounding import check_grounding
from dprsentinel.schemas import Finding, ReviewState, Severity
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate import RuleViolation, run_rule_engine

logger = logging.getLogger(__name__)

_SEVERITY_ORDER: dict[Severity, int] = {
    "Critical": 0,
    "Major": 1,
    "Minor": 2,
    "Advisory": 3,
}


def compute_severity(
    violation: RuleViolation,
    *,
    low_conf_threshold: float = 0.70,
) -> tuple[Severity, float, bool]:
    """Compute final (severity, confidence, needs_verification) per docs/DESIGN.md Section 6."""
    confs = [float(ev.extraction_confidence) for ev in violation.evidence]
    min_conf = round(min(confs), 3) if confs else 0.0

    base: Severity = violation.severity_override or violation.rule.base_severity
    needs_ver = bool(violation.needs_verification)

    # Hard Rule 7 / Section 6: Low extraction confidence downgrades to Advisory with needs_verification=True
    # Exception: explicit Excel #REF! error rows intentionally carry confidence=0.0 on the broken cell,
    # while the sheet-level finding itself is high-confidence deterministic detection.
    is_excel_err_finding = violation.rule.id == "BQ-001" and "error_row_count" in violation.computed
    if is_excel_err_finding:
        min_conf = 0.99
    elif min_conf < low_conf_threshold:
        base = "Advisory"
        needs_ver = True

    # Unverified GD rules always carry needs_verification=True (UI displays "rule awaiting expert verification")
    if violation.rule.family == "GD" and not violation.rule.verified:
        needs_ver = True

    return base, min_conf, needs_ver


def build_finding(
    violation: RuleViolation,
    *,
    finding_id: str,
    rule_pack_version: str,
    low_conf_threshold: float = 0.70,
    llm_provider: LLMProvider | None = None,
) -> Finding:
    """Convert a deterministic RuleViolation into a schema-validated Finding v1.0."""
    severity, confidence, needs_ver = compute_severity(
        violation,
        low_conf_threshold=low_conf_threshold,
    )

    statement = violation.template_statement
    text_source: str = "template"

    if llm_provider is not None and llm_provider.mode != "none":
        candidate = llm_provider.reword_observation(
            statement,
            {
                "rule_id": violation.rule.id,
                "evidence": [e.model_dump() for e in violation.evidence],
                "computed": violation.computed,
            },
        )
        if candidate:
            g_res = check_grounding(candidate, violation.evidence, violation.requirement, violation.computed)
            if g_res.ok:
                statement = candidate
                text_source = "llm_reworded"
            else:
                logger.warning(
                    "Rejected LLM reworded text for %s (%s): ungrounded tokens %s; falling back to template.",
                    finding_id,
                    violation.rule.id,
                    g_res.ungrounded_tokens,
                )

    return Finding(
        id=finding_id,
        rule_id=violation.rule.id,
        rule_pack_version=rule_pack_version,
        category=violation.rule.category,
        severity=severity,
        title=violation.title,
        statement=statement,
        evidence=violation.evidence,
        requirement=violation.requirement,
        computed=violation.computed,
        suggested_action=violation.suggested_action,
        confidence=confidence,
        needs_verification=needs_ver,
        machine_generated=True,
        text_source=text_source,  # type: ignore[arg-type]
        review=ReviewState(status="pending"),
    )


def validate_and_generate_findings(
    store: CanonicalStore,
    *,
    rule_pack_path: pathlib.Path | str | None = None,
    llm_provider: LLMProvider | None = None,
    only_rule_ids: set[str] | None = None,
    save_to_store: bool = True,
) -> tuple[list[Finding], dict[str, Any]]:
    """Run M5 rule engine and M6 observation generator deterministically over CanonicalStore."""
    tolerances = load_tolerances()
    low_conf_threshold = float(tolerances.get("confidence", {}).get("low_confidence_threshold", 0.70))
    provider = llm_provider or LLMProvider()

    pack, violations, counts_by_rule = run_rule_engine(
        store,
        rule_pack_path=rule_pack_path,
        only_rule_ids=only_rule_ids,
    )

    # Sort deterministically for idempotent OBS IDs (Hard Rule 10)
    def _sort_key(v: RuleViolation) -> tuple:
        sev, _, _ = compute_severity(v, low_conf_threshold=low_conf_threshold)
        ev0 = v.evidence[0]
        return (
            _SEVERITY_ORDER.get(sev, 9),
            v.rule.id,
            ev0.doc_id,
            str(ev0.page or ev0.sheet or ""),
            ev0.locator,
            v.title,
        )

    violations_sorted = sorted(violations, key=_sort_key)

    findings: list[Finding] = []
    grounding_warnings = 0
    for idx, v in enumerate(violations_sorted, start=1):
        fid = f"OBS-{idx:06d}"
        finding = build_finding(
            v,
            finding_id=fid,
            rule_pack_version=pack.version,
            low_conf_threshold=low_conf_threshold,
            llm_provider=provider,
        )
        # Audit template grounding too (strict verification)
        g_audit = check_grounding(finding.statement, finding.evidence, finding.requirement, finding.computed)
        if not g_audit.ok:
            grounding_warnings += 1
        findings.append(finding)

    sev_counts = {
        s: sum(1 for f in findings if f.severity == s)
        for s in ("Critical", "Major", "Minor", "Advisory")
    }
    stats = {
        "rule_pack_version": pack.version,
        "llm_mode": provider.mode,
        "total_findings": len(findings),
        "by_severity": sev_counts,
        "by_rule": {k: v for k, v in sorted(counts_by_rule.items()) if v > 0},
        "grounding_warnings": grounding_warnings,
    }

    if save_to_store:
        store.save_findings(findings)
        store.record_rule_run(
            run_id=f"RUN-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
            rule_pack_version=pack.version,
            llm_mode=provider.mode,
            documents_count=len(store.get_documents()),
            findings_count=len(findings),
            stats=stats,
        )

    return findings, stats
