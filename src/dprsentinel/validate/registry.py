"""Rule pack loader, validator registry, and RuleViolation model (M5)."""

from __future__ import annotations

import json
import pathlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from dprsentinel.config import RULES_DIR, load_yaml
from dprsentinel.schemas import EvidenceRecord, RequirementRef, Severity
from dprsentinel.store.db import CanonicalStore


@dataclass(frozen=True)
class RuleDefinition:
    id: str
    family: str
    category: str
    description: str
    base_severity: Severity
    source: str
    clause: str
    verified: bool
    status: str  # 'active' | 'needs_expert_input'
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class RulePack:
    name: str
    version: str
    rules: dict[str, RuleDefinition]


@dataclass
class RuleViolation:
    """Raw deterministic rule violation passed to the M6 observation generator."""

    rule: RuleDefinition
    title: str
    template_statement: str
    suggested_action: str
    evidence: list[EvidenceRecord]
    computed: dict[str, Any] = field(default_factory=dict)
    severity_override: Severity | None = None
    magnitude_level: str = "normal"  # 'minor', 'major', 'critical', 'normal'
    needs_verification: bool = False
    target_entity_id: str | None = None

    @property
    def requirement(self) -> RequirementRef:
        return RequirementRef(
            source=self.rule.source,
            clause=self.rule.clause,
            verified_by_expert=self.rule.verified,
        )


ValidatorFn = Callable[[CanonicalStore, RuleDefinition, dict[str, Any]], list[RuleViolation]]

_REGISTRY: dict[str, ValidatorFn] = {}


def register_rule(rule_id: str) -> Callable[[ValidatorFn], ValidatorFn]:
    def _decorator(fn: ValidatorFn) -> ValidatorFn:
        _REGISTRY[rule_id.upper()] = fn
        return fn

    return _decorator


def get_validator(rule_id: str) -> ValidatorFn | None:
    return _REGISTRY.get(rule_id.upper())


def registered_rule_ids() -> list[str]:
    return sorted(_REGISTRY.keys())


def load_rule_pack(pack_path: pathlib.Path | str | None = None) -> RulePack:
    path = pathlib.Path(pack_path) if pack_path else (RULES_DIR / "nhai_dpr_v0_1.yaml")
    data = load_yaml(path)
    rules: dict[str, RuleDefinition] = {}
    for item in data.get("rules", []):
        rd = RuleDefinition(
            id=str(item["id"]).upper(),
            family=str(item["family"]).upper(),
            category=str(item["category"]),
            description=str(item["description"]),
            base_severity=item["base_severity"],
            source=str(item.get("source", "")),
            clause=str(item.get("clause", "")),
            verified=bool(item.get("verified", False)),
            status=str(item.get("status", "active")),
            params=dict(item.get("params") or {}),
        )
        rules[rd.id] = rd
    return RulePack(
        name=str(data.get("rule_pack_name", "nhai_dpr_core")),
        version=str(data.get("rule_pack_version", "0.1.0")),
        rules=rules,
    )


def evidence_from_json(evidence_json: str, preferred_keys: tuple[str, ...] = ()) -> EvidenceRecord:
    """Deserialize an EvidenceRecord from a DB row's evidence_json blob."""
    blob = json.loads(evidence_json) if isinstance(evidence_json, str) else evidence_json
    if isinstance(blob, dict):
        for k in preferred_keys:
            if k in blob and isinstance(blob[k], dict):
                return EvidenceRecord.model_validate(blob[k])
        if "doc_id" in blob:
            return EvidenceRecord.model_validate(blob)
        for v in blob.values():
            if isinstance(v, dict) and "doc_id" in v:
                return EvidenceRecord.model_validate(v)
    raise ValueError(f"Could not extract EvidenceRecord from evidence_json: {str(evidence_json)[:120]}")
