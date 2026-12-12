"""Deterministic rule engine runner (M5)."""

from __future__ import annotations

import pathlib

from dprsentinel.config import load_tolerances
from dprsentinel.store.db import CanonicalStore

# Import rule modules so decorators register all validators
from dprsentinel.validate import rules_bq, rules_ch, rules_cp, rules_gd, rules_xd  # noqa: F401
from dprsentinel.validate.registry import (
    RulePack,
    RuleViolation,
    get_validator,
    load_rule_pack,
)


def run_rule_engine(
    store: CanonicalStore,
    *,
    rule_pack_path: pathlib.Path | str | None = None,
    only_rule_ids: set[str] | None = None,
) -> tuple[RulePack, list[RuleViolation], dict[str, int]]:
    """Run all active rules from the versioned YAML rule pack over CanonicalStore."""
    pack = load_rule_pack(rule_pack_path)
    tolerances = load_tolerances()

    all_violations: list[RuleViolation] = []
    counts_by_rule: dict[str, int] = {}

    for rule_id, rule_def in pack.rules.items():
        if only_rule_ids is not None and rule_id not in only_rule_ids:
            continue
        if rule_def.status != "active":
            continue
        validator = get_validator(rule_id)
        if validator is None:
            continue
        viols = validator(store, rule_def, tolerances)
        counts_by_rule[rule_id] = len(viols)
        all_violations.extend(viols)

    return pack, all_violations, counts_by_rule
