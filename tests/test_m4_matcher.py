"""M4 Cross-document entity matcher unit tests on synthetic cases."""

from __future__ import annotations

from dprsentinel.match import match_structure_sets


def _rec(
    sid: str,
    stype: str,
    ch_m: float,
    total_span: float | None = 20.0,
    sr: str = "1",
    basis: str = "design",
) -> dict:
    return {
        "structure_id": sid,
        "structure_type": stype,
        "chainage_m": ch_m,
        "chainage_basis": basis,
        "total_span_m": total_span,
        "serial_no": sr,
    }


def test_m4_exact_and_shifted_matches() -> None:
    a = [
        _rec("A1", "vup", 130250.0, 20.0, "1"),
        _rec("A2", "lvup", 136310.0, 12.0, "4"),
        _rec("A3", "minor_bridge", 145000.0, 24.0, "7"),
    ]
    b = [
        _rec("B1", "vup", 130250.0, 20.0, "1"),
        _rec("B2", "lvup", 136305.0, 12.0, "4"),  # 5 m shift -> still strong match
        _rec("B3", "minor_bridge", 145000.0, 24.0, "7"),
    ]
    res = match_structure_sets(a, b, source_a="schedule_b", source_b="main_report")
    assert len(res.matched) == 3
    assert len(res.ambiguous) == 0
    assert len(res.unmatched_a) == 0
    assert len(res.unmatched_b) == 0
    m2 = next(m for m in res.matched if m.structure_id_a == "A2")
    assert m2.structure_id_b == "B2"
    assert m2.delta_chainage_m == 5.0
    assert m2.score > 0.90


def test_m4_unmatched_both_directions() -> None:
    a = [
        _rec("A1", "vup", 130250.0, 20.0, "1"),
        _rec("A2", "vup", 150000.0, 20.0, "2"),  # missing in B
    ]
    b = [
        _rec("B1", "vup", 130250.0, 20.0, "1"),
        _rec("B3", "lvup", 165000.0, 12.0, "3"),  # extra in B
    ]
    res = match_structure_sets(a, b)
    assert len(res.matched) == 1
    assert [u.structure_id_a for u in res.unmatched_a] == ["A2"]
    assert [u.structure_id_b for u in res.unmatched_b] == ["B3"]


def test_m4_ambiguous_score_band_and_near_tie() -> None:
    # 30 m chainage shift + same-family type diff (vup vs lvup) + span diff -> score lands in [0.60, 0.72) ambiguous band
    a = [_rec("A1", "vup", 130000.0, 20.0, "1")]
    b = [_rec("B1", "lvup", 130020.0, 12.0, "1")]
    res = match_structure_sets(a, b)
    assert len(res.ambiguous) == 1
    assert 0.60 <= res.ambiguous[0].score < 0.72


def test_m4_never_matches_existing_against_design_basis() -> None:
    a = [_rec("A1", "minor_bridge", 120000.0, 20.0, "1", basis="design")]
    b = [_rec("B1", "minor_bridge", 120000.0, 20.0, "1", basis="existing")]
    res = match_structure_sets(a, b)
    assert len(res.matched) == 0
    assert len(res.unmatched_a) == 1
    assert len(res.unmatched_b) == 1


def test_m4_outside_window_rejected() -> None:
    a = [_rec("A1", "vup", 130000.0, 20.0, "1")]
    b = [_rec("B1", "vup", 130080.0, 20.0, "1")]  # 80m > 50m default window
    res = match_structure_sets(a, b)
    assert len(res.matched) == 0
    assert len(res.unmatched_a) == 1
    assert len(res.unmatched_b) == 1


def test_m4_empty_inputs() -> None:
    res = match_structure_sets([], [_rec("B1", "vup", 130000.0)])
    assert len(res.unmatched_b) == 1
    res2 = match_structure_sets([], [])
    assert len(res2.all_items) == 0
