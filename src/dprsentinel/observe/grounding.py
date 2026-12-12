"""Grounding check on all observation text (Hard Rule 5, docs/DESIGN.md Section 8).

Every number, chainage, and code/structure identifier appearing in an observation's text
must be grounded in that observation's evidence, requirement, or computed fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from dprsentinel.normalize import format_chainage
from dprsentinel.schemas import EvidenceRecord, RequirementRef

_CHAINAGE_TOKEN_RE = re.compile(r"\b\d{1,4}\+\d{3}(?:\.\d+)?\b")
_NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_+.\-])\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z0-9_+])")
_ID_TOKEN_RE = re.compile(
    r"\b(?:IRC\s*[-:]\s*(?:SP\s*[-:]\s*)?\d+\s*[-:]\s*\d{4}|TCS-\d+[A-Z]?|(?:CH|XD|BQ|CP|GD)-\d{3})\b",
    re.I,
)


@dataclass(frozen=True)
class GroundingResult:
    ok: bool
    ungrounded_tokens: list[str] = field(default_factory=list)
    checked_chainages: list[str] = field(default_factory=list)
    checked_numbers: list[str] = field(default_factory=list)
    checked_identifiers: list[str] = field(default_factory=list)


def _flatten_strings_and_numbers(obj: Any, out_strings: list[str], out_nums: set[float]) -> None:
    if obj is None:
        return
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        fv = float(obj)
        out_nums.add(fv)
        out_nums.add(abs(fv))
        out_strings.append(f"{fv:g}")
        out_strings.append(f"{fv:.2f}")
        # If numeric looks like a chainage in metres, also allow its Km+mmm representation
        if 0.0 <= fv <= 5_000_000.0:
            out_strings.append(format_chainage(fv))
        return
    if isinstance(obj, str):
        out_strings.append(obj)
        for m in _NUMBER_TOKEN_RE.finditer(obj):
            try:
                out_nums.add(float(m.group(0).replace(",", "")))
            except ValueError:
                pass
        return
    if isinstance(obj, (list, tuple, set)):
        for item in obj:
            _flatten_strings_and_numbers(item, out_strings, out_nums)
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            out_strings.append(str(k))
            _flatten_strings_and_numbers(v, out_strings, out_nums)


def _norm_id(tok: str) -> str:
    return re.sub(r"\s+", "", tok.upper()).replace("–", "-")


def check_grounding(
    text: str,
    evidence: list[EvidenceRecord],
    requirement: RequirementRef,
    computed: dict[str, Any],
) -> GroundingResult:
    """Verify every chainage, number, and code identifier in `text` is grounded in structured fields."""
    grounded_strings: list[str] = []
    grounded_nums: set[float] = set()

    for ev in evidence:
        _flatten_strings_and_numbers(
            {
                "doc_id": ev.doc_id,
                "doc_name": ev.doc_name,
                "page": ev.page,
                "sheet": ev.sheet,
                "cell": ev.cell,
                "locator": ev.locator,
                "field": ev.field,
                "extracted_value": ev.extracted_value,
                "raw_text": ev.raw_text,
            },
            grounded_strings,
            grounded_nums,
        )

    _flatten_strings_and_numbers(
        {"source": requirement.source, "clause": requirement.clause},
        grounded_strings,
        grounded_nums,
    )
    _flatten_strings_and_numbers(computed, grounded_strings, grounded_nums)

    grounded_blob = " | ".join(grounded_strings)
    grounded_chainages = set(_CHAINAGE_TOKEN_RE.findall(grounded_blob))
    # Also derive chainage strings from bare metre values in grounded_nums
    for n in list(grounded_nums):
        if 1000.0 <= n <= 5_000_000.0:
            grounded_chainages.add(format_chainage(n))
    grounded_ids = {_norm_id(m.group(0)) for m in _ID_TOKEN_RE.finditer(grounded_blob)}

    ungrounded: list[str] = []

    # 1. Check chainages in text (strip them before plain number extraction so '130' and '250' aren't double-checked)
    chainages_in_text = _CHAINAGE_TOKEN_RE.findall(text)
    for ch in chainages_in_text:
        if ch not in grounded_chainages:
            ungrounded.append(ch)

    # 2. Check identifiers (IRC codes, TCS codes, rule IDs)
    ids_in_text = [m.group(0) for m in _ID_TOKEN_RE.finditer(text)]
    for ident in ids_in_text:
        if _norm_id(ident) not in grounded_ids:
            ungrounded.append(ident)

    # 3. Check standalone numbers (excluding numbers already part of chainages or grounded doc names/IDs)
    scrubbed = _CHAINAGE_TOKEN_RE.sub(" ", text)
    scrubbed = _ID_TOKEN_RE.sub(" ", scrubbed)
    for ev in evidence:
        if ev.doc_name:
            scrubbed = scrubbed.replace(ev.doc_name, " ")
        if ev.locator:
            scrubbed = scrubbed.replace(ev.locator, " ")
    if requirement.source:
        scrubbed = scrubbed.replace(requirement.source, " ")
    if requirement.clause:
        scrubbed = scrubbed.replace(requirement.clause, " ")

    numbers_in_text = _NUMBER_TOKEN_RE.findall(scrubbed)
    for num_str in numbers_in_text:
        val = float(num_str.replace(",", ""))
        # Accept exact/near match (accounts for display rounding like 35.35 or 14.3% vs 14.28%)
        matched = any(abs(val - gn) <= max(0.06, abs(gn) * 0.002) for gn in grounded_nums)
        if not matched:
            ungrounded.append(num_str)

    return GroundingResult(
        ok=(len(ungrounded) == 0),
        ungrounded_tokens=ungrounded,
        checked_chainages=chainages_in_text,
        checked_numbers=numbers_in_text,
        checked_identifiers=ids_in_text,
    )
