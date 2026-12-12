"""BOQ arithmetic, duplicate, count, and unit consistency validators (BQ-001 through BQ-006)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from dprsentinel.store.db import CanonicalStore
from dprsentinel.validate.registry import RuleDefinition, RuleViolation, evidence_from_json, register_rule


@register_rule("BQ-001")
def check_bq_001(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-001: Quantity x Rate != Amount beyond tolerance, plus Excel formula errors (#REF!/#VALUE!)."""
    abs_tol = float(rule.params.get("abs_tolerance", tolerances.get("arithmetic", {}).get("row_abs_tolerance", 0.01)))
    rel_tol = float(rule.params.get("rel_tolerance", tolerances.get("arithmetic", {}).get("row_rel_tolerance", 0.0005)))
    crit_amt = float(tolerances.get("arithmetic", {}).get("critical_impact_amount", 1_000_000.0))
    maj_amt = float(tolerances.get("arithmetic", {}).get("major_impact_amount", 10_000.0))

    violations: list[RuleViolation] = []
    err_by_sheet: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for item in store.fetch_all("boq_items"):
        if item["item_kind"] == "excel_error":
            err_by_sheet[item["sheet"]].append(item)
            continue
        if item["item_kind"] != "line_item":
            continue
        qty, rate, amt = item.get("quantity"), item.get("rate"), item.get("amount")
        if qty is None or rate is None or amt is None:
            continue
        expected = round(float(qty) * float(rate), 2)
        actual = round(float(amt), 2)
        delta = round(abs(expected - actual), 2)
        allowed = max(abs_tol, abs(expected) * rel_tol)
        if delta > allowed:
            ev = evidence_from_json(item["evidence_json"], ("amount", "row"))
            if delta >= crit_amt:
                sev = "Critical"
            elif delta >= maj_amt:
                sev = "Major"
            else:
                sev = "Minor"
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"BOQ arithmetic error in '{item['sheet']}' row {item['row_idx']}: delta {delta:,.2f}",
                    template_statement=(
                        f"In {ev.doc_name} ({ev.locator}), item {item.get('item_code') or item.get('sr_no') or item['row_idx']} "
                        f"has quantity {float(qty):g} x rate {float(rate):g} = {expected:,.2f}, "
                        f"whereas stated amount is {actual:,.2f} (delta {delta:,.2f})."
                    ),
                    suggested_action="Correct the quantity x rate formula or unit conversion in the BOQ abstract sheet.",
                    evidence=[ev],
                    computed={
                        "item_ref": str(item.get("item_code") or item.get("sr_no") or item["row_idx"]),
                        "quantity": float(qty),
                        "rate": float(rate),
                        "expected_amount": expected,
                        "stated_amount": actual,
                        "delta": delta,
                        "tolerance": round(allowed, 4),
                    },
                    severity_override=sev,  # type: ignore[arg-type]
                    target_entity_id=item["boq_id"],
                )
            )

    # Group Excel #REF!/#VALUE! formula errors per sheet (concise, high-signal, evidence-linked!)
    for sheet, err_items in sorted(err_by_sheet.items()):
        evs = [evidence_from_json(it["evidence_json"], ("amount", "row")) for it in err_items[:3]]
        violations.append(
            RuleViolation(
                rule=rule,
                title=f"Broken Excel formula references ({len(err_items)} error rows) in sheet '{sheet}'",
                template_statement=(
                    f"BOQ sheet '{sheet}' in {evs[0].doc_name} contains {len(err_items)} row(s) with broken "
                    f"Excel formula references (#REF!/#VALUE!/#N/A), starting at {evs[0].locator}."
                ),
                suggested_action=f"Repair broken cell references in BOQ sheet '{sheet}' and recompute sheet and recap totals.",
                evidence=evs,
                computed={"sheet": sheet, "error_row_count": len(err_items)},
                severity_override="Critical",
                target_entity_id=err_items[0]["boq_id"],
            )
        )

    return violations


@register_rule("BQ-002")
def check_bq_002(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-002: BOQ sheet subtotal/total does not match sum of its line items."""
    abs_tol = float(rule.params.get("abs_tolerance", tolerances.get("arithmetic", {}).get("subtotal_abs_tolerance", 5.0)))
    rel_tol = float(rule.params.get("rel_tolerance", 0.0005))
    crit_amt = float(tolerances.get("arithmetic", {}).get("critical_impact_amount", 1_000_000.0))

    by_sheet: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in store.fetch_all("boq_items"):
        by_sheet[item["sheet"]].append(item)

    violations: list[RuleViolation] = []
    for sheet, items in sorted(by_sheet.items()):
        line_items = [i for i in items if i["item_kind"] == "line_item" and i.get("amount") is not None]
        subtotals = [i for i in items if i["item_kind"] == "subtotal" and i.get("amount") is not None]
        if not line_items or not subtotals:
            continue
        # Compare against the first primary Total row (excluding "Say Rs." rounded copy if both exist)
        primary_subs = [s for s in subtotals if "say" not in (s.get("description") or "").lower()]
        sub = primary_subs[0] if primary_subs else subtotals[0]

        preceding_lines = [i for i in line_items if int(i["row_idx"]) < int(sub["row_idx"])]
        if not preceding_lines:
            continue
        calc_sum = round(sum(float(i["amount"]) for i in preceding_lines), 2)
        stated = round(float(sub["amount"]), 2)
        delta = round(abs(calc_sum - stated), 2)
        allowed = max(abs_tol, abs(calc_sum) * rel_tol)
        if delta > allowed:
            ev_sub = evidence_from_json(sub["evidence_json"], ("amount", "row"))
            ev_first = evidence_from_json(preceding_lines[0]["evidence_json"], ("amount", "row"))
            sev = "Critical" if delta >= crit_amt else ("Major" if delta >= 1000.0 else "Minor")
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"BOQ total mismatch in '{sheet}': stated {stated:,.2f} vs sum {calc_sum:,.2f}",
                    template_statement=(
                        f"In {ev_sub.doc_name} ({ev_sub.locator}), the {len(preceding_lines)} line items in sheet "
                        f"'{sheet}' sum to {calc_sum:,.2f}, whereas stated total is {stated:,.2f} (delta {delta:,.2f})."
                    ),
                    suggested_action=f"Audit summation range of total row in sheet '{sheet}' for omitted or mis-referenced line items.",
                    evidence=[ev_sub, ev_first],
                    computed={
                        "sheet": sheet,
                        "line_item_count": len(preceding_lines),
                        "calculated_sum": calc_sum,
                        "stated_total": stated,
                        "delta": delta,
                    },
                    severity_override=sev,  # type: ignore[arg-type]
                    target_entity_id=sub["boq_id"],
                )
            )
    return violations


@register_rule("BQ-003")
def check_bq_003(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-003: Duplicate BOQ line item (same code, normalized description, and sheet)."""
    seen: dict[tuple[str, str, str], dict[str, Any]] = {}
    violations: list[RuleViolation] = []
    for item in store.fetch_all("boq_items"):
        if item["item_kind"] != "line_item":
            continue
        code = (item.get("item_code") or "").strip().lower()
        desc = " ".join((item.get("description") or "").strip().lower().split())[:100]
        if not desc:
            continue
        key = (item["sheet"].strip().lower(), code, desc)
        if key in seen:
            prev = seen[key]
            # Ignore zero-quantity placeholder duplicates
            if (item.get("amount") or 0.0) == 0.0 and (prev.get("amount") or 0.0) == 0.0:
                continue
            ev_a = evidence_from_json(prev["evidence_json"], ("description", "row"))
            ev_b = evidence_from_json(item["evidence_json"], ("description", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Duplicate BOQ item in '{item['sheet']}' (rows {prev['row_idx']} and {item['row_idx']})",
                    template_statement=(
                        f"Sheet '{item['sheet']}' in {ev_a.doc_name} contains duplicate BOQ item "
                        f"{item.get('item_code') or item['row_idx']} at {ev_a.locator} and {ev_b.locator}."
                    ),
                    suggested_action="Verify whether the repeated BOQ item is double-counted and remove any duplicate costed row.",
                    evidence=[ev_a, ev_b],
                    computed={
                        "sheet": item["sheet"],
                        "item_code": item.get("item_code"),
                        "row_a": prev["row_idx"],
                        "row_b": item["row_idx"],
                        "amount_a": prev.get("amount"),
                        "amount_b": item.get("amount"),
                    },
                    target_entity_id=item["boq_id"],
                )
            )
        else:
            seen[key] = item
    return violations


@register_rule("BQ-004")
def check_bq_004(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-004: BOQ structure counts inconsistent with Schedule B structure counts."""
    structs = store.fetch_all("structures")
    sb_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    boq_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for s in structs:
        if s["doc_role"] == "schedule_b" and s["chainage_basis"] == "design":
            sb_by_type[s["structure_type"]].append(s)
        elif s["doc_role"] == "boq" and s["chainage_basis"] == "design":
            boq_by_type[s["structure_type"]].append(s)

    violations: list[RuleViolation] = []
    shared_types = sorted(set(sb_by_type.keys()) & set(boq_by_type.keys()))
    for stype in shared_types:
        n_sb = len(sb_by_type[stype])
        n_boq = len(boq_by_type[stype])
        if n_sb != n_boq:
            ev_sb = evidence_from_json(sb_by_type[stype][0]["evidence_json"], ("row", "chainage"))
            ev_boq = evidence_from_json(boq_by_type[stype][0]["evidence_json"], ("row", "chainage"))
            delta = abs(n_boq - n_sb)
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"BOQ count for {stype} ({n_boq}) differs from Schedule B ({n_sb})",
                    template_statement=(
                        f"Cost Estimate BOQ ({ev_boq.doc_name}, starting {ev_boq.locator}) lists {n_boq} {stype}(s), "
                        f"whereas Schedule B ({ev_sb.doc_name}, starting {ev_sb.locator}) tabulates {n_sb} design-chainage {stype}(s) "
                        f"(delta {delta})."
                    ),
                    suggested_action=f"Reconcile the {delta} missing/extra {stype}(s) between BOQ cost sheets and Schedule B.",
                    evidence=[ev_sb, ev_boq],
                    computed={
                        "structure_type": stype,
                        "schedule_b_count": n_sb,
                        "boq_count": n_boq,
                        "delta": delta,
                    },
                    target_entity_id=boq_by_type[stype][0]["structure_id"],
                )
            )
    return violations


@register_rule("BQ-005")
def check_bq_005(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-005: Unit inconsistent for the same BOQ item code across sheets."""
    by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in store.fetch_all("boq_items"):
        if item["item_kind"] != "line_item":
            continue
        code = (item.get("item_code") or "").strip()
        cu = item.get("canonical_unit")
        # Ignore bare sheet-local integer serial numbers (e.g. "1", "2"); compare real SOR codes (e.g. "3.16", "5.1.A (i)")
        if code and cu and not code.isdigit():
            by_code[code].append(item)

    violations: list[RuleViolation] = []
    for code, items in sorted(by_code.items()):
        unit_counts = Counter(i["canonical_unit"] for i in items)
        if len(unit_counts) > 1:
            units = sorted(unit_counts.keys())
            it_a = next(i for i in items if i["canonical_unit"] == units[0])
            it_b = next(i for i in items if i["canonical_unit"] == units[1])
            ev_a = evidence_from_json(it_a["evidence_json"], ("unit", "row"))
            ev_b = evidence_from_json(it_b["evidence_json"], ("unit", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"Inconsistent units for BOQ item code {code}: {units[0]} vs {units[1]}",
                    template_statement=(
                        f"BOQ item code {code} uses canonical unit {units[0]} at {ev_a.locator} "
                        f"versus {units[1]} at {ev_b.locator} in {ev_a.doc_name}."
                    ),
                    suggested_action=f"Standardize measurement unit and rate basis for BOQ item {code} across all abstract sheets.",
                    evidence=[ev_a, ev_b],
                    computed={"item_code": code, "unit_a": units[0], "unit_b": units[1]},
                    target_entity_id=it_a["boq_id"],
                )
            )
    return violations


@register_rule("BQ-006")
def check_bq_006(store: CanonicalStore, rule: RuleDefinition, tolerances: dict[str, Any]) -> list[RuleViolation]:
    """BQ-006: Item code absent from reference SOR list (inactive unless reference_codes provided)."""
    ref_codes = set(rule.params.get("reference_codes") or [])
    if not ref_codes:
        return []
    violations: list[RuleViolation] = []
    for item in store.fetch_all("boq_items"):
        code = (item.get("item_code") or "").strip()
        if item["item_kind"] == "line_item" and code and code not in ref_codes:
            ev = evidence_from_json(item["evidence_json"], ("item_code", "row"))
            violations.append(
                RuleViolation(
                    rule=rule,
                    title=f"BOQ item code {code} absent from reference SOR list",
                    template_statement=f"BOQ item code {code} at {ev.locator} in {ev.doc_name} is not present in the configured reference SOR list.",
                    suggested_action="Verify whether item code is a non-SOR rate-analysis item and attach rate justification.",
                    evidence=[ev],
                    computed={"item_code": code},
                    target_entity_id=item["boq_id"],
                )
            )
    return violations
