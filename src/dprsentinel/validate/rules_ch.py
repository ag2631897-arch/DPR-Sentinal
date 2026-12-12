"""Chainage integrity validators (CH-001 through CH-005)."""

from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Any

from dprsentinel.normalize import format_chainage, parse_chainage
from dprsentinel.schemas import EvidenceRecord
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate.registry import RuleDefinition, RuleViolation, evidence_from_json, register_rule


def _project_design_limits(store: CanonicalStore) -> tuple[float | None, float | None, EvidenceRecord | None]:
    """Derive consensus design start and end chainage across documents."""
    params = store.fetch_all("project_params")
    starts = [p for p in params if p["param_name"] == "design_start_chainage_m" and p["value_num"] is not None]
    ends = [p for p in params if p["param_name"] == "design_end_chainage_m" and p["value_num"] is not None]
    if not starts or not ends:
        return None, None, None
    start_m = float(median([float(p["value_num"]) for p in starts]))
    end_m = float(median([float(p["value_num"]) for p in ends]))
    ref_ev = evidence_from_json(starts[0]["evidence_json"], ("design_start_chainage_m",))
    return start_m, end_m, ref_ev


@register_rule("CH-001")
def check_ch_001(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CH-001: Unparseable or ambiguous chainage values in structures."""
    violations: list[RuleViolation] = []
    for s in store.fetch_all("structures"):
        raw = s.get("raw_chainage") or ""
        if s.get("chainage_m") is None:
            res = parse_chainage(raw)
            ev = evidence_from_json(s["evidence_json"], ("chainage", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Unparseable chainage '{raw}' in {ev.doc_name}",
                    template_statement=(
                        f"Chainage value '{raw}' for {s['structure_type']} at {ev.locator} in {ev.doc_name} "
                        f"could not be parsed ({res.error or 'invalid_format'})."
                    ),
                    suggested_action="Verify and standardize chainage notation to Km+mmm format in the schedule.",
                    evidence=[ev],
                    computed={"raw_chainage": raw, "error": res.error or "invalid_format"},
                    target_entity_id=s["structure_id"],
                )
            )
    return violations


@register_rule("CH-002")
def check_ch_002(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CH-002: Non-monotonic or overlapping chainages in ordered TCS & speed-deviation schedules."""
    overlap_tol = float(rule.params.get("overlap_tolerance_m", tolerances.get("project_length", {}).get("overlap_tolerance_m", 1.0)))
    violations: list[RuleViolation] = []

    by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in store.fetch_all("tcs_sections"):
        by_doc[row["doc_id"]].append(row)

    for _doc_id, rows in by_doc.items():
        # Preserve extraction order (by tcs_id)
        rows.sort(key=lambda r: r["tcs_id"])
        for idx, cur in enumerate(rows):
            if cur["start_m"] is None or cur["end_m"] is None:
                continue
            s_m, e_m = float(cur["start_m"]), float(cur["end_m"])
            if e_m < s_m - overlap_tol:
                ev = evidence_from_json(cur["evidence_json"], ("tcs_row",))
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Inverted TCS chainage range {format_chainage(s_m)} to {format_chainage(e_m)}",
                        template_statement=(
                            f"TCS section {cur['tcs_code']} in {ev.doc_name} ({ev.locator}) has end chainage "
                            f"{format_chainage(e_m)} less than start chainage {format_chainage(s_m)}."
                        ),
                        suggested_action="Correct inverted start/end chainages in the TCS schedule.",
                        evidence=[ev],
                        computed={"start_m": s_m, "end_m": e_m, "delta_m": round(e_m - s_m, 2)},
                        target_entity_id=cur["tcs_id"],
                    )
                )
            if idx > 0 and rows[idx - 1]["end_m"] is not None:
                prev = rows[idx - 1]
                prev_end = float(prev["end_m"])
                overlap = prev_end - s_m
                if overlap > overlap_tol:
                    ev_prev = evidence_from_json(prev["evidence_json"], ("tcs_row",))
                    ev_cur = evidence_from_json(cur["evidence_json"], ("tcs_row",))
                    violations.append(
                        RuleViolation(
                            rule=rule,
                            title=f"Overlapping/non-monotonic TCS chainages ({overlap:.1f} m overlap)",
                            template_statement=(
                                f"In {ev_cur.doc_name}, section {cur['tcs_code']} starting at {format_chainage(s_m)} "
                                f"({ev_cur.locator}) overlaps or reverses prior section {prev['tcs_code']} ending at "
                                f"{format_chainage(prev_end)} ({ev_prev.locator}) by {overlap:.1f} m."
                            ),
                            suggested_action="Reconcile overlapping chainage limits between consecutive TCS rows.",
                            evidence=[ev_prev, ev_cur],
                            computed={"prev_end_m": prev_end, "cur_start_m": s_m, "overlap_m": round(overlap, 2)},
                            target_entity_id=cur["tcs_id"],
                        )
                    )
    return violations


@register_rule("CH-003")
def check_ch_003(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CH-003: Structure or TCS section chainage outside project design limits."""
    start_m, end_m, ref_ev = _project_design_limits(store)
    if start_m is None or end_m is None:
        return []
    buf = float(rule.params.get("limit_buffer_m", 5.0))
    violations: list[RuleViolation] = []

    for s in store.fetch_all("structures"):
        if s["chainage_basis"] != "design" or s["chainage_m"] is None:
            continue
        ch = float(s["chainage_m"])
        if ch < start_m - buf or ch > end_m + buf:
            ev = evidence_from_json(s["evidence_json"], ("chainage", "row"))
            evs = [ev] + ([ref_ev] if ref_ev is not None else [])
            delta = round((start_m - ch) if ch < start_m else (ch - end_m), 2)
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Structure {s['structure_type']} at {format_chainage(ch)} outside project limits",
                    template_statement=(
                        f"{s['structure_type']} at design chainage {format_chainage(ch)} in {ev.doc_name} ({ev.locator}) "
                        f"falls outside project limits {format_chainage(start_m)} to {format_chainage(end_m)} by {delta} m."
                    ),
                    suggested_action="Confirm whether chainage is erroneous (e.g., existing vs design basis) or outside project scope.",
                    evidence=evs,
                    computed={
                        "chainage_m": ch,
                        "project_start_m": start_m,
                        "project_end_m": end_m,
                        "delta_m": delta,
                    },
                    target_entity_id=s["structure_id"],
                )
            )
    return violations


@register_rule("CH-004")
def check_ch_004(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CH-004: Sum of section lengths differs from project or stated total length beyond tolerance."""
    len_tol = float(rule.params.get("length_tolerance_m", tolerances.get("project_length", {}).get("tolerance_m", 10.0)))
    row_tol = float(rule.params.get("row_length_tolerance_m", 1.0))
    start_m, end_m, ref_ev = _project_design_limits(store)
    expected_project_len = round(end_m - start_m, 2) if (start_m is not None and end_m is not None) else None

    violations: list[RuleViolation] = []

    # 1. TCS schedules total length vs project length & individual row (end - start) vs stated_length_m
    by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in store.fetch_all("tcs_sections"):
        by_doc[row["doc_id"]].append(row)

    for _doc_id, rows in by_doc.items():
        rows.sort(key=lambda r: r["tcs_id"])
        sum_calc = 0.0
        sum_stated = 0.0
        for r in rows:
            if r["start_m"] is None or r["end_m"] is None:
                continue
            calc = round(float(r["end_m"]) - float(r["start_m"]), 2)
            if calc > 0:
                sum_calc += calc
            if r["stated_length_m"] is not None:
                st = float(r["stated_length_m"])
                sum_stated += st
                if abs(calc - st) > row_tol:
                    ev = evidence_from_json(r["evidence_json"], ("tcs_row",))
                    violations.append(
                        RuleViolation(
                            rule=rule,
                            title=f"TCS row length {st:.1f} m differs from chainage span {calc:.1f} m",
                            template_statement=(
                                f"In {ev.doc_name} ({ev.locator}), TCS row {r['tcs_code']} spans "
                                f"{format_chainage(float(r['start_m']))} to {format_chainage(float(r['end_m']))} "
                                f"({calc:.1f} m) but lists length {st:.1f} m (delta {abs(calc - st):.1f} m)."
                            ),
                            suggested_action="Reconcile stated section length with start and end chainages.",
                            evidence=[ev],
                            computed={"calculated_length_m": calc, "stated_length_m": st, "delta_m": round(abs(calc - st), 2)},
                            severity_override="Minor" if abs(calc - st) <= len_tol else "Major",
                            target_entity_id=r["tcs_id"],
                        )
                    )

        if expected_project_len is not None and rows and abs(sum_calc - expected_project_len) > len_tol:
            ev_first = evidence_from_json(rows[0]["evidence_json"], ("tcs_row",))
            ev_last = evidence_from_json(rows[-1]["evidence_json"], ("tcs_row",))
            evs = [ev_first, ev_last] + ([ref_ev] if ref_ev else [])
            delta = round(abs(sum_calc - expected_project_len), 2)
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"TCS schedule total length ({sum_calc:.1f} m) differs from project length ({expected_project_len:.1f} m)",
                    template_statement=(
                        f"Sum of {len(rows)} TCS sections in {ev_first.doc_name} ({ev_first.locator} to {ev_last.locator}) "
                        f"is {sum_calc:.1f} m, which differs from project design length {expected_project_len:.1f} m "
                        f"by {delta:.1f} m (tolerance {len_tol:.1f} m)."
                    ),
                    suggested_action="Verify whether TCS schedule covers the complete project corridor or contains stale project data.",
                    evidence=evs,
                    computed={
                        "section_count": len(rows),
                        "sum_section_length_m": round(sum_calc, 2),
                        "expected_project_length_m": expected_project_len,
                        "delta_m": delta,
                        "tolerance_m": len_tol,
                    },
                    severity_override="Critical" if delta > 1000.0 else "Major",
                    target_entity_id=rows[0]["tcs_id"],
                )
            )

    # 2. Schedule D speed-deviation section sum vs stated total row
    curves = store.fetch_all("alignment_curves")
    dev_rows = [c for c in curves if c["curve_kind"] == "speed_deviation" and c["stated_length_m"] is not None]
    dev_totals = [c for c in curves if c["curve_kind"] == "speed_deviation_total" and c["stated_length_m"] is not None]
    if dev_rows and dev_totals:
        sum_dev = round(sum(float(c["stated_length_m"]) for c in dev_rows), 2)
        tot_rec = dev_totals[0]
        stated_tot = float(tot_rec["stated_length_m"])
        delta = round(abs(sum_dev - stated_tot), 2)
        if delta > row_tol:
            ev_tot = evidence_from_json(tot_rec["evidence_json"], ("total_length",))
            ev_first = evidence_from_json(dev_rows[0]["evidence_json"], ("row",))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Design-speed deviation table total ({stated_tot:.0f} m) differs from sum of rows ({sum_dev:.0f} m)",
                    template_statement=(
                        f"In {ev_tot.doc_name} ({ev_tot.locator}), the {len(dev_rows)} design-speed deviation sections "
                        f"sum to {sum_dev:.0f} m, whereas the stated total is {stated_tot:.0f} m (delta {delta:.1f} m)."
                    ),
                    suggested_action="Correct the arithmetic total in the Schedule D design-speed deviation table.",
                    evidence=[ev_tot, ev_first],
                    computed={
                        "row_count": len(dev_rows),
                        "sum_rows_m": sum_dev,
                        "stated_total_m": stated_tot,
                        "delta_m": delta,
                    },
                    severity_override="Minor" if delta <= len_tol else "Major",
                    target_entity_id=tot_rec["curve_id"],
                )
            )
    return violations


@register_rule("CH-005")
def check_ch_005(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """CH-005: Unexplained gap between consecutive TCS sections."""
    gap_tol = float(rule.params.get("gap_tolerance_m", tolerances.get("project_length", {}).get("gap_tolerance_m", 1.0)))
    violations: list[RuleViolation] = []

    by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in store.fetch_all("tcs_sections"):
        by_doc[row["doc_id"]].append(row)

    for _doc_id, rows in by_doc.items():
        rows.sort(key=lambda r: r["tcs_id"])
        for idx in range(1, len(rows)):
            prev, cur = rows[idx - 1], rows[idx]
            if prev["end_m"] is None or cur["start_m"] is None:
                continue
            gap = round(float(cur["start_m"]) - float(prev["end_m"]), 2)
            if gap > gap_tol:
                ev_prev = evidence_from_json(prev["evidence_json"], ("tcs_row",))
                ev_cur = evidence_from_json(cur["evidence_json"], ("tcs_row",))
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Unexplained {gap:.1f} m gap between consecutive TCS sections",
                        template_statement=(
                            f"In {ev_cur.doc_name}, a {gap:.1f} m chainage gap exists between section {prev['tcs_code']} "
                            f"ending at {format_chainage(float(prev['end_m']))} ({ev_prev.locator}) and section "
                            f"{cur['tcs_code']} starting at {format_chainage(float(cur['start_m']))} ({ev_cur.locator})."
                        ),
                        suggested_action="Account for the missing chainage stretch (e.g., bridge/structure length or TCS omission).",
                        evidence=[ev_prev, ev_cur],
                        computed={"prev_end_m": float(prev["end_m"]), "cur_start_m": float(cur["start_m"]), "gap_m": gap},
                        target_entity_id=cur["tcs_id"],
                    )
                )
    return violations
