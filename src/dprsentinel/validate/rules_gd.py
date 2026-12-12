"""Geometric & cross-section code compliance validators (GD-001 through GD-008).

Hard Rule 2: ALL thresholds are read strictly from rule.params (loaded from rules/*.yaml).
Zero IRC/MoRTH thresholds are hardcoded in Python code.
"""

from __future__ import annotations

from typing import Any

from dprsentinel.normalize import format_chainage
from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate.registry import RuleDefinition, RuleViolation, evidence_from_json, register_rule


@register_rule("GD-001")
def check_gd_001(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-001: Minimum horizontal curve radius vs design speed (reads min_radius_by_speed from YAML)."""
    table: dict[str, float] = {str(k): float(v) for k, v in (rule.params.get("min_radius_by_speed") or {}).items()}
    if not table:
        return []
    violations: list[RuleViolation] = []
    for c in store.fetch_all("alignment_curves"):
        if c["curve_kind"] != "horizontal" or c["radius_m"] is None or c["design_speed_kmph"] is None:
            continue
        sp_key = str(int(round(float(c["design_speed_kmph"]))))
        if sp_key not in table:
            continue
        min_r = table[sp_key]
        actual_r = float(c["radius_m"])
        if actual_r < min_r:
            ev = evidence_from_json(c["evidence_json"], ("radius",))
            ch_str = format_chainage(float(c["station_m"])) if c["station_m"] is not None else c["curve_name"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Horizontal curve radius {actual_r:g} m < minimum {min_r:g} m at {ch_str} ({sp_key} km/h)",
                    template_statement=(
                        f"Horizontal curve {c['curve_name']} at {ch_str} in {ev.doc_name} ({ev.locator}) has radius "
                        f"{actual_r:g} m for design speed {sp_key} km/h, below rule minimum {min_r:g} m "
                        f"({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Verify curve radius against approved speed restriction or redesign horizontal alignment.",
                    evidence=[ev],
                    computed={"radius_m": actual_r, "min_radius_m": min_r, "design_speed_kmph": float(sp_key), "delta": round(min_r - actual_r, 2)},
                    target_entity_id=c["curve_id"],
                )
            )
    return violations


@register_rule("GD-002")
def check_gd_002(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-002: Carriageway, paved shoulder, median, and service road width compliance from YAML."""
    p = rule.params
    cw_open_min = p.get("carriageway_open_min_m")
    cw_built_min = p.get("carriageway_builtup_min_m")
    ps_min = p.get("paved_shoulder_min_m")
    med_min = p.get("median_min_m")
    sr_min = p.get("service_road_min_m")
    sr_max = p.get("service_road_max_m")

    violations: list[RuleViolation] = []
    for row in store.fetch_all("project_params"):
        val = row.get("value_num")
        if val is None:
            continue
        v = float(val)
        pname = row["param_name"]
        ev = evidence_from_json(row["evidence_json"], (pname,))

        if pname == "carriageway_width_open_m" and cw_open_min is not None and v < float(cw_open_min):
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Open-country carriageway width {v:g} m below minimum {float(cw_open_min):g} m",
                    template_statement=(
                        f"Open-country paved carriageway width in {ev.doc_name} ({ev.locator}) is {v:g} m, "
                        f"below the {float(cw_open_min):g} m requirement ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Verify carriageway cross-section width against Schedule B Clause 1.1 and TCS drawings.",
                    evidence=[ev],
                    computed={"actual_m": v, "min_m": float(cw_open_min), "delta": round(float(cw_open_min) - v, 2)},
                    target_entity_id=row["param_id"],
                )
            )
        elif pname == "carriageway_width_builtup_m" and cw_built_min is not None and v < float(cw_built_min):
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Built-up carriageway width {v:g} m below minimum {float(cw_built_min):g} m",
                    template_statement=(
                        f"Built-up paved carriageway width in {ev.doc_name} ({ev.locator}) is {v:g} m, "
                        f"below the {float(cw_built_min):g} m requirement ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Verify built-up carriageway width against Schedule B Clause 1.1.2.",
                    evidence=[ev],
                    computed={"actual_m": v, "min_m": float(cw_built_min), "delta": round(float(cw_built_min) - v, 2)},
                    target_entity_id=row["param_id"],
                )
            )
        elif pname == "paved_shoulder_width_m" and ps_min is not None and v < float(ps_min):
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Paved shoulder width {v:g} m below minimum {float(ps_min):g} m",
                    template_statement=(
                        f"Paved shoulder width in {ev.doc_name} ({ev.locator}) is {v:g} m, "
                        f"below the {float(ps_min):g} m minimum ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Increase paved shoulder width to meet IRC:SP:84-2019 Clause 2.6 or document deviation in Schedule D.",
                    evidence=[ev],
                    computed={"actual_m": v, "min_m": float(ps_min), "delta": round(float(ps_min) - v, 2)},
                    target_entity_id=row["param_id"],
                )
            )
        elif pname == "median_width_m" and med_min is not None and v < float(med_min):
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Median width {v:g} m below minimum {float(med_min):g} m",
                    template_statement=(
                        f"Median width in {ev.doc_name} ({ev.locator}) is {v:g} m, "
                        f"below the {float(med_min):g} m minimum ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Verify median width against IRC-119:2015 Clause 5.9 and Schedule B Clause 1.2.",
                    evidence=[ev],
                    computed={"actual_m": v, "min_m": float(med_min), "delta": round(float(med_min) - v, 2)},
                    target_entity_id=row["param_id"],
                )
            )
        elif pname == "service_road_width_m":
            if (sr_min is not None and v < float(sr_min)) or (sr_max is not None and v > float(sr_max)):
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Anomalous service/slip road carriageway width {v:g} m (expected {float(sr_min):g}-{float(sr_max):g} m)",
                        template_statement=(
                            f"Service/slip road table entry in {ev.doc_name} ({ev.locator}) lists carriageway width "
                            f"{v:g} m, outside the expected {float(sr_min):g} to {float(sr_max):g} m range "
                            f"({rule.source}, {rule.clause})."
                        ),
                        suggested_action="Check for data-entry error (e.g., section length copied into width column) and correct in Schedule B.",
                        evidence=[ev],
                        computed={
                            "actual_m": v,
                            "min_m": float(sr_min) if sr_min is not None else None,
                            "max_m": float(sr_max) if sr_max is not None else None,
                        },
                        target_entity_id=row["param_id"],
                    )
                )
    return violations


@register_rule("GD-003")
def check_gd_003(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-003: ROW width vs minimum (inactive until expert supplies min_row_m in YAML)."""
    min_row = rule.params.get("min_row_m")
    if min_row is None:
        return []
    violations: list[RuleViolation] = []
    for row in store.fetch_all("project_params"):
        if row["param_name"] == "row_width_m" and row.get("value_num") is not None:
            v = float(row["value_num"])
            if v < float(min_row):
                ev = evidence_from_json(row["evidence_json"], ("row_width_m",))
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"ROW width {v:g} m below minimum {float(min_row):g} m",
                        template_statement=f"ROW width in {ev.doc_name} ({ev.locator}) is {v:g} m, below minimum {float(min_row):g} m ({rule.source}, {rule.clause}).",
                        suggested_action="Confirm proposed ROW or record deviation in Schedule D.",
                        evidence=[ev],
                        computed={"actual_m": v, "min_m": float(min_row)},
                        target_entity_id=row["param_id"],
                    )
                )
    return violations


@register_rule("GD-004")
def check_gd_004(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-004: Culvert minimum span/vent (inactive until expert supplies min_span_m in YAML)."""
    min_span = rule.params.get("min_span_m")
    if min_span is None:
        return []
    violations: list[RuleViolation] = []
    for s in store.fetch_all("structures"):
        if s["structure_family"] == "culvert" and s.get("max_span_m") is not None:
            sp = float(s["max_span_m"])
            if sp < float(min_span):
                ev = evidence_from_json(s["evidence_json"], ("span_arrangement", "row"))
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Culvert span {sp:g} m below minimum {float(min_span):g} m",
                        template_statement=f"Culvert at {s['raw_chainage']} in {ev.doc_name} ({ev.locator}) has span {sp:g} m below minimum {float(min_span):g} m ({rule.source}, {rule.clause}).",
                        suggested_action="Increase culvert vent size or justify hydraulically.",
                        evidence=[ev],
                        computed={"actual_m": sp, "min_m": float(min_span)},
                        target_entity_id=s["structure_id"],
                    )
                )
    return violations


@register_rule("GD-005")
def check_gd_005(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-005: Minimum vertical & horizontal clearances at vehicular underpasses (VUP/LVUP/SVUP)."""
    limits: dict[str, dict[str, float]] = rule.params.get("min_clearances") or {}
    if not limits:
        return []
    violations: list[RuleViolation] = []

    for s in store.fetch_all("structures"):
        if s["doc_role"] != "schedule_b" or s["chainage_basis"] != "design":
            continue
        stype = s["structure_type"]
        if stype not in limits:
            continue
        req = limits[stype]
        ch_str = format_chainage(float(s["chainage_m"])) if s["chainage_m"] is not None else s["raw_chainage"]

        min_v = req.get("vertical_m")
        actual_v = s.get("vertical_clearance_m")
        if min_v is not None and actual_v is not None and float(actual_v) < float(min_v) - 1e-6:
            ev = evidence_from_json(s["evidence_json"], ("vertical_clearance_m", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"{stype.upper()} vertical clearance {float(actual_v):g} m < minimum {float(min_v):g} m at {ch_str}",
                    template_statement=(
                        f"{stype.upper()} at {ch_str} in {ev.doc_name} ({ev.locator}) specifies vertical clearance "
                        f"{float(actual_v):g} m, below the {float(min_v):g} m minimum ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Increase vertical clearance to meet IRC:SP:84-2019 Clause 2.10.2 or obtain explicit Schedule D deviation.",
                    evidence=[ev],
                    computed={"actual_m": float(actual_v), "min_m": float(min_v), "delta": round(float(min_v) - float(actual_v), 2)},
                    target_entity_id=s["structure_id"],
                )
            )

        min_h = req.get("horizontal_m")
        actual_h = s.get("horizontal_clearance_m")
        if min_h is not None and actual_h is not None and float(actual_h) < float(min_h) - 1e-6:
            ev = evidence_from_json(s["evidence_json"], ("span_arrangement", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"{stype.upper()} horizontal clearance {float(actual_h):g} m < minimum {float(min_h):g} m at {ch_str}",
                    template_statement=(
                        f"{stype.upper()} at {ch_str} in {ev.doc_name} ({ev.locator}) specifies horizontal clearance "
                        f"{float(actual_h):g} m, below the {float(min_h):g} m minimum ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Increase clear span/horizontal clearance to meet IRC:SP:84-2019 Clause 2.10.2.",
                    evidence=[ev],
                    computed={"actual_m": float(actual_h), "min_m": float(min_h), "delta": round(float(min_h) - float(actual_h), 2)},
                    target_entity_id=s["structure_id"],
                )
            )
    return violations


@register_rule("GD-006")
def check_gd_006(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-006: Maximum superelevation (e%) limit on horizontal curves."""
    max_e = rule.params.get("max_superelevation_pct")
    if max_e is None:
        return []
    limit = float(max_e)
    violations: list[RuleViolation] = []
    for c in store.fetch_all("alignment_curves"):
        if c["curve_kind"] != "horizontal" or c.get("superelevation_pct") is None:
            continue
        e_val = float(c["superelevation_pct"])
        # Normalize decimal form (e.g. 0.08 -> 8.0%) if < 0.25
        e_pct = round(e_val * 100.0, 3) if 0 < e_val < 0.25 else round(e_val, 3)
        if e_pct > limit + 1e-6:
            ev = evidence_from_json(c["evidence_json"], ("superelevation", "radius"))
            ch_str = format_chainage(float(c["station_m"])) if c["station_m"] is not None else c["curve_name"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Superelevation {e_pct:g}% exceeds maximum {limit:g}% at {ch_str}",
                    template_statement=(
                        f"Horizontal curve {c['curve_name']} at {ch_str} in {ev.doc_name} ({ev.locator}) has "
                        f"superelevation {e_pct:g}%, exceeding the {limit:g}% limit ({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Cap superelevation at 7% (plain/rolling terrain) and adjust curve radius or transition length.",
                    evidence=[ev],
                    computed={"superelevation_pct": e_pct, "max_pct": limit, "delta": round(e_pct - limit, 3)},
                    target_entity_id=c["curve_id"],
                )
            )
    return violations


@register_rule("GD-007")
def check_gd_007(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-007: Maximum longitudinal gradient (inactive until expert supplies max_gradient_pct in YAML)."""
    max_g = rule.params.get("max_gradient_pct")
    if max_g is None:
        return []
    limit = float(max_g)
    violations: list[RuleViolation] = []
    for c in store.fetch_all("alignment_curves"):
        if c["curve_kind"] != "vertical":
            continue
        for gfield in ("grade_in", "grade_out"):
            gv = c.get(gfield)
            if gv is None:
                continue
            g_pct = abs(float(gv)) * 100.0 if abs(float(gv)) < 0.5 else abs(float(gv))
            if g_pct > limit + 1e-6:
                ev = evidence_from_json(c["evidence_json"], (gfield, "pvi"))
                ch_str = format_chainage(float(c["station_m"])) if c["station_m"] is not None else c["curve_name"]
                violations.append(
                    RuleViolation(
                        rule=rule,
                        title=f"Longitudinal grade {g_pct:.2f}% exceeds maximum {limit:g}% at {ch_str}",
                        template_statement=f"Vertical curve {c['curve_name']} at {ch_str} in {ev.doc_name} ({ev.locator}) has {gfield} of {g_pct:.2f}%, exceeding {limit:g}% ({rule.source}, {rule.clause}).",
                        suggested_action="Flatten vertical profile grade or document limiting-gradient justification.",
                        evidence=[ev],
                        computed={"grade_pct": round(g_pct, 3), "max_pct": limit},
                        target_entity_id=c["curve_id"],
                    )
                )
    return violations


@register_rule("GD-008")
def check_gd_008(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """GD-008: Vertical curve minimum K-value against ISD (Crest) / HSD (Sag) table from Curve Reports."""
    crest_map = {str(k): float(v) for k, v in (rule.params.get("crest_isd_min_k") or {}).items()}
    sag_map = {str(k): float(v) for k, v in (rule.params.get("sag_hsd_min_k") or {}).items()}
    if not crest_map and not sag_map:
        return []

    violations: list[RuleViolation] = []
    for c in store.fetch_all("alignment_curves"):
        if c["curve_kind"] != "vertical" or c.get("k_value") is None or c.get("design_speed_kmph") is None:
            continue
        sp_key = str(int(round(float(c["design_speed_kmph"]))))
        ptype = (c.get("profile_curve_type") or "").strip().lower()
        k_val = float(c["k_value"])

        if "crest" in ptype or "summit" in ptype:
            req_k = crest_map.get(sp_key)
            sd_lbl = "ISD"
        elif "sag" in ptype or "valley" in ptype:
            req_k = sag_map.get(sp_key)
            sd_lbl = "HSD"
        else:
            continue

        if req_k is not None and k_val < req_k - 0.05:
            ev = evidence_from_json(c["evidence_json"], ("k_value", "pvi"))
            ch_str = format_chainage(float(c["station_m"])) if c["station_m"] is not None else c["curve_name"]
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Vertical {ptype} curve K={k_val:g} below {sd_lbl} minimum {req_k:g} at {ch_str} ({sp_key} km/h)",
                    template_statement=(
                        f"Vertical {ptype} curve {c['curve_name']} at {ch_str} in {ev.doc_name} ({ev.locator}) has "
                        f"K-value {k_val:g} at design speed {sp_key} km/h, below {sd_lbl} minimum {req_k:g} "
                        f"({rule.source}, {rule.clause})."
                    ),
                    suggested_action="Lengthen the vertical curve to achieve mandatory Intermediate/Headlight Sight Distance K-value.",
                    evidence=[ev],
                    computed={
                        "k_value": k_val,
                        "min_k_value": req_k,
                        "design_speed_kmph": float(sp_key),
                        "curve_type": ptype,
                        "delta": round(req_k - k_val, 3),
                    },
                    target_entity_id=c["curve_id"],
                )
            )
    return violations
