"""Cross-document consistency validators (XD-001 through XD-006)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from dprsentinel.normalize import format_chainage
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate.registry import RuleDefinition, RuleViolation, evidence_from_json, register_rule


@register_rule("XD-001")
def check_xd_001(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-001: Structure present in one document has no counterpart in another."""
    smap = {r["structure_id"]: r for r in store.fetch_all("structures")}
    violations: list[RuleViolation] = []
    for m in store.fetch_all("matches"):
        if m["status"] == "unmatched_a" and m["structure_id_a"] in smap:
            sa = smap[m["structure_id_a"]]
            ev = evidence_from_json(sa["evidence_json"], ("chainage", "row"))
            ch_str = format_chainage(float(sa["chainage_m"])) if sa["chainage_m"] is not None else sa["raw_chainage"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Unmatched {sa['structure_type']} at {ch_str}: in {m['source_a']}, absent from {m['source_b']}",
                    template_statement=(
                        f"Structure {sa['structure_type']} at design chainage {ch_str} in {ev.doc_name} ({ev.locator}) "
                        f"has no matched counterpart within 50 m in {m['source_b']} (best candidate score {m['score']:.2f})."
                    ),
                    suggested_action=f"Reconcile missing {sa['structure_type']} between {m['source_a']} and {m['source_b']}; verify if shifted beyond 50 m or omitted.",
                    evidence=[ev],
                    computed={
                        "source_a": m["source_a"],
                        "source_b": m["source_b"],
                        "chainage_m": sa["chainage_m"],
                        "window_m": 50.0,
                        "best_score": round(float(m["score"]), 2),
                    },
                    target_entity_id=sa["structure_id"],
                )
            )
        elif m["status"] == "unmatched_b" and m["structure_id_b"] in smap:
            sb = smap[m["structure_id_b"]]
            ev = evidence_from_json(sb["evidence_json"], ("chainage", "row"))
            ch_str = format_chainage(float(sb["chainage_m"])) if sb["chainage_m"] is not None else sb["raw_chainage"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Unmatched {sb['structure_type']} at {ch_str}: in {m['source_b']}, absent from {m['source_a']}",
                    template_statement=(
                        f"Structure {sb['structure_type']} at design chainage {ch_str} in {ev.doc_name} ({ev.locator}) "
                        f"has no matched counterpart within 50 m in {m['source_a']} (best candidate score {m['score']:.2f})."
                    ),
                    suggested_action=f"Reconcile extra {sb['structure_type']} in {m['source_b']} against {m['source_a']}.",
                    evidence=[ev],
                    computed={
                        "source_a": m["source_a"],
                        "source_b": m["source_b"],
                        "chainage_m": sb["chainage_m"],
                        "window_m": 50.0,
                        "best_score": round(float(m["score"]), 2),
                    },
                    target_entity_id=sb["structure_id"],
                )
            )
    return violations


@register_rule("XD-002")
def check_xd_002(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-002: Structure type mismatch for matched or ambiguous pairs across documents."""
    smap = {r["structure_id"]: r for r in store.fetch_all("structures")}
    violations: list[RuleViolation] = []
    for m in store.fetch_all("matches"):
        if m["status"] not in {"matched", "ambiguous"}:
            continue
        sa = smap.get(m["structure_id_a"])
        sb = smap.get(m["structure_id_b"])
        if not sa or not sb:
            continue
        if sa["structure_type"] != sb["structure_type"]:
            ev_a = evidence_from_json(sa["evidence_json"], ("row", "chainage"))
            ev_b = evidence_from_json(sb["evidence_json"], ("row", "chainage"))
            ch_str = format_chainage(float(sa["chainage_m"])) if sa["chainage_m"] is not None else sa["raw_chainage"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Structure type mismatch at {ch_str}: {sa['structure_type']} vs {sb['structure_type']}",
                    template_statement=(
                        f"At design chainage {ch_str}, {ev_a.doc_name} ({ev_a.locator}) classifies the structure as "
                        f"{sa['structure_type']}, whereas {ev_b.doc_name} ({ev_b.locator}) classifies it as "
                        f"{sb['structure_type']} (match score {m['score']:.2f})."
                    ),
                    suggested_action="Harmonize structure classification across technical schedule, report, and BOQ.",
                    evidence=[ev_a, ev_b],
                    computed={
                        "type_a": sa["structure_type"],
                        "type_b": sb["structure_type"],
                        "match_score": m["score"],
                    },
                    needs_verification=(m["status"] == "ambiguous"),
                    target_entity_id=sa["structure_id"],
                )
            )
    return violations


@register_rule("XD-003")
def check_xd_003(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-003: Chainage mismatch for matched structures beyond tolerance."""
    eq_m = float(rule.params.get("equal_m", tolerances.get("chainage", {}).get("equal_m", 1.0)))
    minor_max = float(rule.params.get("minor_max_m", tolerances.get("chainage", {}).get("minor_max_m", 10.0)))
    smap = {r["structure_id"]: r for r in store.fetch_all("structures")}
    violations: list[RuleViolation] = []

    for m in store.fetch_all("matches"):
        if m["status"] not in {"matched", "ambiguous"}:
            continue
        delta = m.get("delta_chainage_m")
        if delta is None or float(delta) <= eq_m:
            continue
        sa = smap.get(m["structure_id_a"])
        sb = smap.get(m["structure_id_b"])
        if not sa or not sb:
            continue
        ev_a = evidence_from_json(sa["evidence_json"], ("chainage", "row"))
        ev_b = evidence_from_json(sb["evidence_json"], ("chainage", "row"))
        ch_a = format_chainage(float(sa["chainage_m"]))
        ch_b = format_chainage(float(sb["chainage_m"]))
        d_val = round(float(delta), 2)
        sev = "Major" if d_val > minor_max else "Minor"
        violations.append(
            RuleViolation(
                rule=rule,
                title=f"Chainage differs by {d_val:g} m for {sa['structure_type']} ({ch_a} vs {ch_b})",
                template_statement=(
                    f"Matched {sa['structure_type']} has design chainage {ch_a} in {ev_a.doc_name} ({ev_a.locator}) "
                    f"versus {ch_b} in {ev_b.doc_name} ({ev_b.locator}), a delta of {d_val:g} m "
                    f"(tolerance {eq_m:g} m; match score {m['score']:.2f})."
                ),
                suggested_action="Reconcile structure chainage against the approved Plan & Profile alignment.",
                evidence=[ev_a, ev_b],
                computed={
                    "delta": d_val,
                    "tolerance": eq_m,
                    "unit": "m",
                    "match_score": m["score"],
                },
                severity_override=sev,  # type: ignore[arg-type]
                needs_verification=(m["status"] == "ambiguous"),
                target_entity_id=sa["structure_id"],
            )
        )
    return violations


@register_rule("XD-004")
def check_xd_004(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-004: Span, length, width, or skew mismatch for matched structures."""
    eq_rel = float(rule.params.get("equal_rel", tolerances.get("dimensions", {}).get("equal_rel", 0.01)))
    minor_rel = float(rule.params.get("minor_max_rel", tolerances.get("dimensions", {}).get("minor_max_rel", 0.05)))
    skew_tol = float(rule.params.get("skew_tolerance_deg", 1.0))

    smap = {r["structure_id"]: r for r in store.fetch_all("structures")}
    violations: list[RuleViolation] = []

    for m in store.fetch_all("matches"):
        if m["status"] not in {"matched", "ambiguous"}:
            continue
        sa = smap.get(m["structure_id_a"])
        sb = smap.get(m["structure_id_b"])
        if not sa or not sb:
            continue

        ch_str = format_chainage(float(sa["chainage_m"])) if sa["chainage_m"] is not None else sa["raw_chainage"]

        # 1. Total span / arrangement check
        sp_a, sp_b = sa.get("total_span_m"), sb.get("total_span_m")
        if sp_a is not None and sp_b is not None and max(float(sp_a), float(sp_b)) > 0:
            delta = round(abs(float(sp_a) - float(sp_b)), 3)
            rel = delta / max(float(sp_a), float(sp_b))
            if rel > eq_rel:
                ev_a = evidence_from_json(sa["evidence_json"], ("span_arrangement", "row"))
                ev_b = evidence_from_json(sb["evidence_json"], ("span_arrangement", "row"))
                if sa["structure_type"] == "major_bridge" and rel > 0.15:
                    sev = "Critical"
                elif rel > minor_rel:
                    sev = "Major"
                else:
                    sev = "Minor"
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Span mismatch for {sa['structure_type']} at {ch_str}: {sa['span_arrangement']} vs {sb['span_arrangement']}",
                        template_statement=(
                            f"For {sa['structure_type']} at {ch_str}, span arrangement is {sa['span_arrangement']} "
                            f"({float(sp_a):g} m total) in {ev_a.doc_name} ({ev_a.locator}) versus "
                            f"{sb['span_arrangement']} ({float(sp_b):g} m total) in {ev_b.doc_name} ({ev_b.locator}), "
                            f"differing by {delta:g} m ({rel * 100:.1f}%, match score {m['score']:.2f})."
                        ),
                        suggested_action="Reconcile span arrangement between the technical schedule and BOQ/report; confirm against the GAD.",
                        evidence=[ev_a, ev_b],
                        computed={
                            "chainage": ch_str,
                            "delta": delta,
                            "rel_delta_pct": round(rel * 100.0, 2),
                            "span_a_m": float(sp_a),
                            "span_b_m": float(sp_b),
                            "unit": "m",
                            "match_score": m["score"],
                        },
                        severity_override=sev,  # type: ignore[arg-type]
                        target_entity_id=sa["structure_id"],
                    )
                )

        # 2. Skew angle mismatch (when both tables explicitly include a Skew column)
        ev_blob_a = sa.get("evidence_json", "")
        ev_blob_b = sb.get("evidence_json", "")
        if '"skew_deg"' in ev_blob_a and '"skew_deg"' in ev_blob_b:
            sk_a = float(sa["skew_deg"]) if sa.get("skew_deg") is not None else 0.0
            sk_b = float(sb["skew_deg"]) if sb.get("skew_deg") is not None else 0.0
            d_sk = round(abs(sk_a - sk_b), 2)
            if d_sk > skew_tol:
                ev_a = evidence_from_json(ev_blob_a, ("skew_deg", "row"))
                ev_b = evidence_from_json(ev_blob_b, ("skew_deg", "row"))
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Skew angle mismatch for {sa['structure_type']} at {ch_str}: {sk_a:g}° vs {sk_b:g}°",
                        template_statement=(
                            f"For {sa['structure_type']} at {ch_str}, skew angle is {sk_a:g} deg in {ev_a.doc_name} "
                            f"({ev_a.locator}) versus {sk_b:g} deg in {ev_b.doc_name} ({ev_b.locator}), "
                            f"a difference of {d_sk:g} deg."
                        ),
                        suggested_action="Align skew angle across Schedule B, Main Report, and structural GAD drawings.",
                        evidence=[ev_a, ev_b],
                        computed={
                            "chainage": ch_str,
                            "delta": d_sk,
                            "skew_a_deg": sk_a,
                            "skew_b_deg": sk_b,
                            "unit": "deg",
                        },
                        severity_override="Major" if d_sk >= 10.0 else "Minor",
                        target_entity_id=sa["structure_id"],
                    )
                )

    return violations


@register_rule("XD-005")
def check_xd_005(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-005: Count mismatch between report/schedule summary tables and tabulated rows."""
    summaries = store.fetch_all("structure_summaries")
    structures = store.fetch_all("structures")

    # Actual row counts in schedule_b (proposed structures)
    sb_counts = Counter(
        s["structure_type"] for s in structures if s["doc_role"] == "schedule_b"
    )
    mr_counts = Counter(
        s["structure_type"] for s in structures if s["doc_role"] == "main_report"
    )

    violations: list[RuleViolation] = []
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in summaries:
        by_type[rec["structure_type"]].append(rec)

    # 1. Cross-summary conflicts (e.g., Main Report Table 6-8 vs Schedule B 7.7)
    for stype, recs in sorted(by_type.items()):
        distinct = {int(r["stated_count"]) for r in recs}
        if len(distinct) > 1:
            # Pick representative highest vs lowest
            recs_sorted = sorted(recs, key=lambda r: (int(r["stated_count"]), r["summary_id"]))
            r_low, r_high = recs_sorted[0], recs_sorted[-1]
            ev_a = evidence_from_json(r_low["evidence_json"], ("count",))
            ev_b = evidence_from_json(r_high["evidence_json"], ("count",))
            delta = int(r_high["stated_count"]) - int(r_low["stated_count"])
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Summary count mismatch for {stype}: {r_low['stated_count']} vs {r_high['stated_count']}",
                    template_statement=(
                        f"Stated total for {stype} is {r_low['stated_count']} in {ev_a.doc_name} ({ev_a.locator}) "
                        f"versus {r_high['stated_count']} in {ev_b.doc_name} ({ev_b.locator}), a discrepancy of {delta}."
                    ),
                    suggested_action=f"Reconcile total {stype} count across Main Report summary tables and Schedule B Section 7.7.",
                    evidence=[ev_a, ev_b],
                    computed={
                        "structure_type": stype,
                        "count_a": int(r_low["stated_count"]),
                        "count_b": int(r_high["stated_count"]),
                        "delta": delta,
                    },
                    target_entity_id=r_low["summary_id"],
                )
            )

        # 2. Summary count vs actual tabulated rows in the same or anchor schedule
        for r in recs:
            stated = int(r["stated_count"])
            if r["doc_role"] == "schedule_b" and stype in sb_counts:
                actual = sb_counts[stype]
                if actual != stated:
                    ev = evidence_from_json(r["evidence_json"], ("count",))
                    violations.append(
                        RuleViolation(
                            rule=rule,
                            title=f"Schedule B summary for {stype} states {stated}, but {actual} rows tabulated",
                            template_statement=(
                                f"In {ev.doc_name} ({ev.locator}), summary states {stated} {stype}(s), "
                                f"whereas {actual} detailed row(s) are tabulated in Schedule B (delta {abs(stated - actual)})."
                            ),
                            suggested_action="Verify whether retained existing structures or omitted rows explain the count difference.",
                            evidence=[ev],
                            computed={"stated_count": stated, "tabulated_count": actual, "delta": abs(stated - actual)},
                            target_entity_id=r["summary_id"],
                        )
                    )
            elif r["doc_role"] == "main_report" and stype in mr_counts:
                actual = mr_counts[stype]
                if actual != stated:
                    ev = evidence_from_json(r["evidence_json"], ("count",))
                    violations.append(
                        RuleViolation(
                            rule=rule,
                            title=f"Main Report summary for {stype} states {stated}, but {actual} rows tabulated in report",
                            template_statement=(
                                f"In {ev.doc_name} ({ev.locator}), summary Table states {stated} {stype}(s), "
                                f"whereas {actual} row(s) appear in the detailed report table (delta {abs(stated - actual)})."
                            ),
                            suggested_action="Correct the structure summary count in Main Report to match the detailed listing.",
                            evidence=[ev],
                            computed={"stated_count": stated, "tabulated_count": actual, "delta": abs(stated - actual)},
                            target_entity_id=r["summary_id"],
                        )
                    )
    return violations


@register_rule("XD-006")
def check_xd_006(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """XD-006: Project-level parameter or governing IRC manual differs across chapters/documents."""
    len_tol = float(rule.params.get("length_tolerance_m", 1.0))
    params = store.fetch_all("project_params")
    violations: list[RuleViolation] = []

    # 1. Design end chainage & project length consistency across documents
    for pname, label in [
        ("design_start_chainage_m", "Project design start chainage"),
        ("design_end_chainage_m", "Project design end chainage"),
        ("project_length_m", "Project design length"),
    ]:
        rows = [p for p in params if p["param_name"] == pname and p["value_num"] is not None]
        if len(rows) < 2:
            continue
        rows_sorted = sorted(rows, key=lambda r: float(r["value_num"]))
        lo, hi = rows_sorted[0], rows_sorted[-1]
        delta = round(float(hi["value_num"]) - float(lo["value_num"]), 2)
        if delta > len_tol:
            ev_a = evidence_from_json(lo["evidence_json"], (pname,))
            ev_b = evidence_from_json(hi["evidence_json"], (pname,))
            val_a_str = format_chainage(float(lo["value_num"])) if "chainage" in pname else f"{float(lo['value_num']):g} m"
            val_b_str = format_chainage(float(hi["value_num"])) if "chainage" in pname else f"{float(hi['value_num']):g} m"
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"{label} differs across documents ({val_a_str} vs {val_b_str})",
                    template_statement=(
                        f"{label} is stated as {val_a_str} in {ev_a.doc_name} ({ev_a.locator}) versus "
                        f"{val_b_str} in {ev_b.doc_name} ({ev_b.locator}), a difference of {delta:g} m."
                    ),
                    suggested_action="Standardize project start/end chainage and total design length identically across Schedules and Main Report.",
                    evidence=[ev_a, ev_b],
                    computed={"param_name": pname, "val_a_m": float(lo["value_num"]), "val_b_m": float(hi["value_num"]), "delta": delta, "unit": "m"},
                    severity_override="Minor" if delta <= 10.0 else "Major",
                    target_entity_id=lo["param_id"],
                )
            )

    # 2. Design length stated in text vs header chainage span (e.g. 56.228 km vs 56.230 km)
    header_lens = [p for p in params if p["param_name"] == "design_length_from_header_m" and p["value_num"] is not None]
    stated_lens = [p for p in params if p["param_name"] == "project_length_m" and p["value_num"] is not None]
    if header_lens and stated_lens:
        h0 = header_lens[0]
        s0 = stated_lens[0]
        delta = round(abs(float(h0["value_num"]) - float(s0["value_num"])), 2)
        if delta > len_tol:
            ev_a = evidence_from_json(h0["evidence_json"], ("design_length_from_header_m",))
            ev_b = evidence_from_json(s0["evidence_json"], ("project_length_m",))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Stated project length ({float(s0['value_num']):g} m) differs from schedule chainage span ({float(h0['value_num']):g} m)",
                    template_statement=(
                        f"Header chainage span in {ev_a.doc_name} ({ev_a.locator}) equals {float(h0['value_num']):g} m, "
                        f"whereas {ev_b.doc_name} ({ev_b.locator}) states project length {float(s0['value_num']):g} m "
                        f"(delta {delta:g} m)."
                    ),
                    suggested_action="Reconcile exact end chainage and design length between DPR report and Technical Schedules.",
                    evidence=[ev_a, ev_b],
                    computed={"header_length_m": float(h0["value_num"]), "stated_length_m": float(s0["value_num"]), "delta": delta, "unit": "m"},
                    severity_override="Minor" if delta <= 10.0 else "Major",
                    target_entity_id=s0["param_id"],
                )
            )

    # 3. Conflicting governing IRC manual cited (e.g. IRC:SP:73-2018 2-Lane vs IRC:SP:84-2019 4-Lane in Schedule D!)
    manuals = [p for p in params if p["param_name"] == "governing_irc_manual" and p["value_text"]]
    distinct_manuals: dict[str, dict[str, Any]] = {}
    for m in manuals:
        distinct_manuals.setdefault(str(m["value_text"]), m)
    if len(distinct_manuals) > 1:
        keys = sorted(distinct_manuals.keys())
        m_a, m_b = distinct_manuals[keys[0]], distinct_manuals[keys[1]]
        ev_a = evidence_from_json(m_a["evidence_json"], ("governing_irc_manual",))
        ev_b = evidence_from_json(m_b["evidence_json"], ("governing_irc_manual",))
        violations.append(
            RuleViolation(
                rule=rule,
                title=f"Conflicting governing IRC manuals cited: {keys[0]} vs {keys[1]}",
                template_statement=(
                    f"{ev_a.doc_name} ({ev_a.locator}) cites {keys[0]} as the governing Manual, "
                    f"whereas {ev_b.doc_name} ({ev_b.locator}) cites {keys[1]} for the same project highway."
                ),
                suggested_action="Remove stale/conflicting IRC manual reference (e.g., IRC:SP:73-2018 for 2-laning) and retain the applicable 4-laning standard (IRC:SP:84-2019).",
                evidence=[ev_a, ev_b],
                computed={"manual_a": keys[0], "manual_b": keys[1]},
                severity_override="Critical",
                target_entity_id=m_a["param_id"],
            )
        )

    return violations
