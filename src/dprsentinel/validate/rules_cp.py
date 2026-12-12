"""Completeness validators (CP-001 through CP-003) and Hard Rule 7 issue surfacing."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from dprsentinel.normalize import format_chainage
from dprsentinel.schemas import EvidenceRecord
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate.registry import RuleDefinition, RuleViolation, evidence_from_json, register_rule


@register_rule("CP-001")
def check_cp_001(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CP-001: Mandatory field empty in technical schedule row (span arrangement or chainage)."""
    need_span = set(
        rule.params.get(
            "types_requiring_span",
            [
                "major_bridge",
                "minor_bridge",
                "box_culvert",
                "pipe_culvert",
                "slab_culvert",
                "vup",
                "lvup",
                "svup",
                "pup",
                "flyover",
            ],
        )
    )
    violations: list[RuleViolation] = []
    for s in store.fetch_all("structures"):
        if s["doc_role"] not in {"schedule_b", "schedule_a"}:
            continue
        if s["structure_type"] in need_span and not (s.get("span_arrangement") or "").strip():
            ev = evidence_from_json(s["evidence_json"], ("row", "chainage"))
            ch_str = format_chainage(float(s["chainage_m"])) if s["chainage_m"] is not None else s["raw_chainage"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Missing span arrangement for {s['structure_type']} at {ch_str}",
                    template_statement=(
                        f"{s['structure_type']} at {ch_str} in {ev.doc_name} ({ev.locator}) has no span arrangement recorded."
                    ),
                    suggested_action="Populate the span/vent arrangement in the technical schedule and confirm against the GAD.",
                    evidence=[ev],
                    computed={"structure_type": s["structure_type"], "missing_field": "span_arrangement"},
                    target_entity_id=s["structure_id"],
                )
            )
    return violations


@register_rule("CP-002")
def check_cp_002(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CP-002: Expected DPR document role missing from package."""
    expected = list(
        rule.params.get(
            "expected_roles",
            ["schedule_a", "schedule_b", "schedule_c", "schedule_d", "main_report", "boq"],
        )
    )
    docs = store.get_documents()
    if not docs:
        return []
    present = {d["role"] for d in docs}
    missing = [r for r in expected if r not in present]
    if not missing:
        return []

    # Attach package-level evidence anchored to first ingested document
    d0 = docs[0]
    ev = EvidenceRecord(
        doc_id=d0["doc_id"],
        doc_name=d0["doc_name"],
        page=1,
        locator="DPR Package Inventory",
        field="expected_roles",
        extracted_value=", ".join(sorted(present)),
        raw_text=f"Ingested roles: {', '.join(sorted(present))}",
        extraction_method="package_inventory",
        extraction_confidence=1.0,
    )
    return [
        RuleViolation(
            rule=rule,
            title=f"Expected DPR component(s) missing from package: {', '.join(missing)}",
            template_statement=(
                f"Submitted DPR package contains {len(docs)} document(s) covering roles ({', '.join(sorted(present))}), "
                f"but is missing expected role(s): {', '.join(missing)}."
            ),
            suggested_action="Verify whether the missing schedule/report/BOQ is omitted or filed under a non-standard filename.",
            evidence=[ev],
            computed={"missing_roles": missing, "present_roles": sorted(present), "document_count": len(docs)},
            target_entity_id="PACKAGE",
        )
    ]


@register_rule("CP-003")
def check_cp_003(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CP-003: Proposed structures in Schedule B lacking explicit drawing/GAD reference numbers."""
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in store.fetch_all("structures"):
        if s["doc_role"] == "schedule_b" and s["chainage_basis"] == "design" and not s.get("drawing_ref"):
            by_type[s["structure_type"]].append(s)

    if not by_type:
        return []

    # Aggregate cleanly per document so officer sees one concise Advisory with count & sample evidence (not 170 noisy duplicates)
    total_missing = sum(len(v) for v in by_type.values())
    sample_recs = [v[0] for _, v in sorted(by_type.items())[:3]]
    evs = [evidence_from_json(r["evidence_json"], ("row", "chainage")) for r in sample_recs]
    return [
        RuleViolation(
            rule=rule,
            title=f"{total_missing} Schedule B structures lack row-level GAD/drawing reference numbers",
            template_statement=(
                f"In {evs[0].doc_name}, {total_missing} proposed structure row(s) across {len(by_type)} structure type(s) "
                f"do not carry an explicit row-level drawing or GAD reference ID (e.g., {evs[0].locator})."
            ),
            suggested_action="Confirm GAD drawing numbers are cross-referenced in Annexure-III of Schedule A / Schedule B for every major structure.",
            evidence=evs,
            computed={
                "missing_drawing_ref_count": total_missing,
                "structure_type_count": len(by_type),
            },
            needs_verification=True,
            target_entity_id=sample_recs[0]["structure_id"],
        )
    ]
