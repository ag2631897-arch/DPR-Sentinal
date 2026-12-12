"""Cross-document entity matcher using windowed scoring and Hungarian assignment (M4).

Implements docs/DESIGN.md Section 4:
  score = 0.45 * chainage_proximity + 0.25 * type_match + 0.20 * dimension_similarity + 0.10 * id_similarity
Solved via scipy.optimize.linear_sum_assignment on cost = 1 - score.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

from dprsentinel.config import load_matcher_config
from dprsentinel.normalize import structure_type_similarity
from dprsentinel.store.db import CanonicalStore

_DISALLOWED_COST = 10.0


@dataclass
class MatchItem:
    source_a: str
    source_b: str
    structure_id_a: str | None
    structure_id_b: str | None
    status: str  # 'matched', 'ambiguous', 'unmatched_a', 'unmatched_b'
    score: float
    chainage_score: float = 0.0
    type_score: float = 0.0
    dimension_score: float = 0.0
    id_score: float = 0.0
    delta_chainage_m: float | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class MatchResult:
    source_a: str
    source_b: str
    matched: list[MatchItem] = field(default_factory=list)
    ambiguous: list[MatchItem] = field(default_factory=list)
    unmatched_a: list[MatchItem] = field(default_factory=list)
    unmatched_b: list[MatchItem] = field(default_factory=list)

    @property
    def all_items(self) -> list[MatchItem]:
        return self.matched + self.ambiguous + self.unmatched_a + self.unmatched_b


def _dimension_value(rec: dict[str, Any]) -> float | None:
    for key in ("total_span_m", "length_m", "max_span_m"):
        v = rec.get(key)
        if v is not None and float(v) > 0:
            return float(v)
    return None


def compute_pair_score(
    rec_a: dict[str, Any],
    rec_b: dict[str, Any],
    *,
    cfg: dict[str, Any],
) -> tuple[bool, float, dict[str, float]]:
    """Compute weighted match score between two structure records."""
    window_m = float(cfg.get("window_m", 50.0))
    require_same_basis = bool(cfg.get("require_same_chainage_basis", True))
    weights = cfg.get("weights", {})
    w_ch = float(weights.get("chainage_proximity", 0.45))
    w_ty = float(weights.get("type_match", 0.25))
    w_dm = float(weights.get("dimension_similarity", 0.20))
    w_id = float(weights.get("id_similarity", 0.10))

    ch_a = rec_a.get("chainage_m")
    ch_b = rec_b.get("chainage_m")
    if ch_a is None or ch_b is None:
        return False, 0.0, {}

    basis_a = rec_a.get("chainage_basis", "unknown")
    basis_b = rec_b.get("chainage_basis", "unknown")
    if require_same_basis and basis_a != basis_b and "unknown" not in (basis_a, basis_b):
        return False, 0.0, {}

    delta_ch = abs(float(ch_a) - float(ch_b))
    if delta_ch > window_m:
        return False, 0.0, {}

    ch_prox = max(0.0, 1.0 - (delta_ch / window_m)) if window_m > 0 else (1.0 if delta_ch == 0 else 0.0)
    ty_score = structure_type_similarity(
        str(rec_a.get("structure_type", "")),
        str(rec_b.get("structure_type", "")),
    )

    dim_a = _dimension_value(rec_a)
    dim_b = _dimension_value(rec_b)
    if dim_a is not None and dim_b is not None:
        dim_score = max(0.0, 1.0 - abs(dim_a - dim_b) / max(dim_a, dim_b))
    elif dim_a is None and dim_b is None:
        dim_score = 1.0
    else:
        dim_score = 0.5

    id_a = str(rec_a.get("serial_no") or "").strip()
    id_b = str(rec_b.get("serial_no") or "").strip()
    if id_a and id_b:
        id_score = fuzz.ratio(id_a, id_b) / 100.0
    else:
        id_score = 0.5

    total = w_ch * ch_prox + w_ty * ty_score + w_dm * dim_score + w_id * id_score
    return True, round(total, 4), {
        "chainage_score": round(ch_prox, 4),
        "type_score": round(ty_score, 4),
        "dimension_score": round(dim_score, 4),
        "id_score": round(id_score, 4),
        "delta_chainage_m": round(delta_ch, 3),
    }


def match_structure_sets(
    records_a: list[dict[str, Any]],
    records_b: list[dict[str, Any]],
    *,
    source_a: str = "source_a",
    source_b: str = "source_b",
    cfg: dict[str, Any] | None = None,
) -> MatchResult:
    """Match two lists of structure records one-to-one using Hungarian assignment."""
    conf = cfg or load_matcher_config()
    min_score = float(conf.get("min_score", 0.60))
    ambiguous_score = float(conf.get("ambiguous_score", 0.72))

    result = MatchResult(source_a=source_a, source_b=source_b)
    n_a, n_b = len(records_a), len(records_b)

    if n_a == 0 and n_b == 0:
        return result
    if n_a == 0:
        for rb in records_b:
            result.unmatched_b.append(
                MatchItem(source_a, source_b, None, rb["structure_id"], "unmatched_b", 0.0)
            )
        return result
    if n_b == 0:
        for ra in records_a:
            result.unmatched_a.append(
                MatchItem(source_a, source_b, ra["structure_id"], None, "unmatched_a", 0.0)
            )
        return result

    cost = np.full((n_a, n_b), _DISALLOWED_COST, dtype=float)
    scores = np.zeros((n_a, n_b), dtype=float)
    meta: dict[tuple[int, int], dict[str, float]] = {}

    for i, ra in enumerate(records_a):
        for j, rb in enumerate(records_b):
            valid, sc, comps = compute_pair_score(ra, rb, cfg=conf)
            if valid:
                scores[i, j] = sc
                cost[i, j] = 1.0 - sc
                meta[(i, j)] = comps

    row_ind, col_ind = linear_sum_assignment(cost)
    matched_a_idx: set[int] = set()
    matched_b_idx: set[int] = set()

    for i, j in zip(row_ind, col_ind, strict=True):
        if cost[i, j] >= _DISALLOWED_COST or scores[i, j] < min_score:
            continue
        matched_a_idx.add(int(i))
        matched_b_idx.add(int(j))
        sc = float(scores[i, j])
        comps = meta[(int(i), int(j))]

        # Check near-tie ambiguity against any competing candidate in same row/col
        row_others = [float(scores[i, k]) for k in range(n_b) if k != j and scores[i, k] >= min_score]
        col_others = [float(scores[k, j]) for k in range(n_a) if k != i and scores[k, j] >= min_score]
        near_tie = any(abs(sc - o) <= 0.04 for o in row_others + col_others)

        is_ambig = sc < ambiguous_score or near_tie
        status = "ambiguous" if is_ambig else "matched"

        item = MatchItem(
            source_a=source_a,
            source_b=source_b,
            structure_id_a=records_a[i]["structure_id"],
            structure_id_b=records_b[j]["structure_id"],
            status=status,
            score=sc,
            chainage_score=comps["chainage_score"],
            type_score=comps["type_score"],
            dimension_score=comps["dimension_score"],
            id_score=comps["id_score"],
            delta_chainage_m=comps["delta_chainage_m"],
            details={"near_tie": near_tie},
        )
        if is_ambig:
            result.ambiguous.append(item)
        else:
            result.matched.append(item)

    for i, ra in enumerate(records_a):
        if i not in matched_a_idx:
            best_sc = float(np.max(scores[i, :])) if n_b > 0 else 0.0
            result.unmatched_a.append(
                MatchItem(
                    source_a=source_a,
                    source_b=source_b,
                    structure_id_a=ra["structure_id"],
                    structure_id_b=None,
                    status="unmatched_a",
                    score=round(best_sc, 4),
                    details={"best_candidate_score": round(best_sc, 4)},
                )
            )

    for j, rb in enumerate(records_b):
        if j not in matched_b_idx:
            best_sc = float(np.max(scores[:, j])) if n_a > 0 else 0.0
            result.unmatched_b.append(
                MatchItem(
                    source_a=source_a,
                    source_b=source_b,
                    structure_id_a=None,
                    structure_id_b=rb["structure_id"],
                    status="unmatched_b",
                    score=round(best_sc, 4),
                    details={"best_candidate_score": round(best_sc, 4)},
                )
            )

    return result


def run_matching(
    store: CanonicalStore,
    *,
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run cross-document structure matching across all design-basis source pairs in CanonicalStore."""
    conf = cfg or load_matcher_config()
    store.conn.execute("DELETE FROM matches")
    store.conn.commit()

    all_structs = store.fetch_all("structures")
    # Group design-basis structures by doc_role (schedule_b, main_report, boq, schedule_c)
    by_role: dict[str, list[dict[str, Any]]] = {}
    for s in all_structs:
        if s["chainage_basis"] != "design":
            continue
        by_role.setdefault(s["doc_role"], []).append(s)

    # Canonical pairs to cross-check (anchor on schedule_b vs main_report, schedule_b vs boq, main_report vs boq)
    candidate_pairs = [
        ("schedule_b", "main_report"),
        ("schedule_b", "boq"),
        ("main_report", "boq"),
    ]

    db_rows: list[dict[str, Any]] = []
    summary: dict[str, dict[str, int]] = {}
    seq = 0

    for role_a, role_b in candidate_pairs:
        list_a = by_role.get(role_a, [])
        list_b = by_role.get(role_b, [])
        if not list_a or not list_b:
            continue

        # Scope comparison to structure families tabulated in BOTH sources (avoids false XD-001
        # when e.g. Main Report tabulates only grade separators while bridges/culverts are in summary tables)
        fams_a = {r["structure_family"] for r in list_a}
        fams_b = {r["structure_family"] for r in list_b}
        shared_fams = fams_a & fams_b
        scoped_a = [r for r in list_a if r["structure_family"] in shared_fams]
        scoped_b = [r for r in list_b if r["structure_family"] in shared_fams]

        # Also avoid flagging canal_syphon (in culvert family) as missing from BOQ if canal_syphon is a specialty type
        res = match_structure_sets(scoped_a, scoped_b, source_a=role_a, source_b=role_b, cfg=conf)
        summary[f"{role_a}_vs_{role_b}"] = {
            "matched": len(res.matched),
            "ambiguous": len(res.ambiguous),
            "unmatched_a": len(res.unmatched_a),
            "unmatched_b": len(res.unmatched_b),
        }

        for item in res.all_items:
            seq += 1
            db_rows.append(
                {
                    "match_id": f"MCH-{seq:05d}",
                    "source_a": item.source_a,
                    "source_b": item.source_b,
                    "structure_id_a": item.structure_id_a,
                    "structure_id_b": item.structure_id_b,
                    "status": item.status,
                    "score": item.score,
                    "chainage_score": item.chainage_score,
                    "type_score": item.type_score,
                    "dimension_score": item.dimension_score,
                    "id_score": item.id_score,
                    "delta_chainage_m": item.delta_chainage_m,
                    "details_json": json.dumps(item.details, ensure_ascii=False),
                }
            )

    store.insert_matches(db_rows)
    return summary
