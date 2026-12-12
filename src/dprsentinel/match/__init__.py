"""Cross-document entity matching package."""

from dprsentinel.match.matcher import (
    MatchItem,
    MatchResult,
    compute_pair_score,
    match_structure_sets,
    run_matching,
)

__all__ = [
    "MatchItem",
    "MatchResult",
    "compute_pair_score",
    "match_structure_sets",
    "run_matching",
]
