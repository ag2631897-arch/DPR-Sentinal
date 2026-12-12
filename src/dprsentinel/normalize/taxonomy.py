"""Structure-type taxonomy normalizer (M2).

Loads canonical highway structure types, families, and synonyms from
config/profiles/default.yaml and never raises on malformed input.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from rapidfuzz import fuzz

from dprsentinel.config import load_profile


@dataclass(frozen=True)
class TaxonomyResult:
    ok: bool
    canonical_type: str
    family: str
    raw_text: str
    confidence: float
    matched_synonym: str | None = None
    error: str | None = None


def _clean_label(text: str) -> str:
    s = " ".join(text.strip().lower().split())
    s = re.sub(r"\([^)]*\)", lambda m: " " + m.group(0)[1:-1] + " ", s)
    s = re.sub(r"[^a-z0-9/+\-\s]", " ", s)
    return " ".join(s.split())


@lru_cache(maxsize=4)
def _build_lookup(profile_name: str = "default") -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    profile = load_profile(profile_name)
    tax = profile.get("structure_taxonomy", {})
    syn_to_canon: dict[str, tuple[str, str]] = {}
    canon_to_family: dict[str, str] = {}
    for canon, info in tax.items():
        fam = info.get("family", "other")
        canon_to_family[canon] = fam
        syn_to_canon[_clean_label(canon.replace("_", " "))] = (canon, fam)
        for syn in info.get("synonyms", []):
            syn_to_canon[_clean_label(syn)] = (canon, fam)
    return syn_to_canon, canon_to_family


def normalize_structure_type(
    raw: Any,
    *,
    profile_name: str = "default",
) -> TaxonomyResult:
    """Normalize a structure type label into canonical type and family. Never raises."""
    if raw is None:
        return TaxonomyResult(False, "unknown", "unknown", "", 0.0, None, "empty_input")
    raw_str = str(raw)
    cleaned = _clean_label(raw_str)
    if not cleaned or cleaned in {"-", "nil", "n/a", "na", "none"}:
        return TaxonomyResult(False, "unknown", "unknown", raw_str, 0.0, None, "empty_or_nil")

    syn_to_canon, _ = _build_lookup(profile_name)

    # 1. Exact synonym match
    if cleaned in syn_to_canon:
        canon, fam = syn_to_canon[cleaned]
        return TaxonomyResult(True, canon, fam, raw_str, 1.0, cleaned)

    # 2. Longest token-bounded substring match (e.g., "Proposed Box Culvert (New)" -> box_culvert)
    best_sub: tuple[int, str, str, str] | None = None
    for syn, (canon, fam) in syn_to_canon.items():
        if len(syn) < 2:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(syn)}(?![a-z0-9])", cleaned):
            cand = (len(syn), syn, canon, fam)
            if best_sub is None or cand[0] > best_sub[0]:
                best_sub = cand
    if best_sub is not None:
        _, syn, canon, fam = best_sub
        return TaxonomyResult(True, canon, fam, raw_str, 0.92, syn)

    # 3. Fuzzy match fallback (high threshold to prevent false conflation)
    best_fuzz = (0.0, "", "", "")
    for syn, (canon, fam) in syn_to_canon.items():
        if len(syn) < 4:
            continue
        score = fuzz.ratio(cleaned, syn) / 100.0
        if score > best_fuzz[0]:
            best_fuzz = (score, syn, canon, fam)
    if best_fuzz[0] >= 0.85:
        score, syn, canon, fam = best_fuzz
        return TaxonomyResult(True, canon, fam, raw_str, round(score * 0.9, 3), syn)

    return TaxonomyResult(False, "unknown", "unknown", raw_str, 0.0, None, "unrecognized_structure_type")


def structure_type_similarity(
    type_a: str,
    type_b: str,
    *,
    profile_name: str = "default",
) -> float:
    """Compute taxonomy similarity per docs/DESIGN.md Section 4: exact=1.0, same family=0.5, else 0.0."""
    res_a = normalize_structure_type(type_a, profile_name=profile_name)
    res_b = normalize_structure_type(type_b, profile_name=profile_name)
    if not res_a.ok or not res_b.ok:
        return 0.0
    if res_a.canonical_type == res_b.canonical_type:
        return 1.0
    if res_a.family == res_b.family:
        return 0.5
    return 0.0
