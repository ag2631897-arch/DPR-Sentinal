"""M2 Normalization Library unit tests (65+ tests covering chainage, units, spans, taxonomy, malformed inputs)."""

from __future__ import annotations

import pytest

from dprsentinel.normalize import (
    format_chainage,
    normalize_structure_type,
    normalize_unit_name,
    parse_chainage,
    parse_chainage_range,
    parse_quantity_with_unit,
    parse_span_arrangement,
    structure_type_similarity,
)

# --- 1. Valid chainage formats (22 cases) ---


@pytest.mark.parametrize(
    ("raw", "expected_m", "expected_basis", "expected_kind"),
    [
        ("Km 12+340", 12340.0, "unknown", "plus"),
        ("12+340", 12340.0, "unknown", "plus"),
        ("12.340", 12340.0, "unknown", "decimal_km"),
        ("12340 m", 12340.0, "unknown", "meters"),
        ("CH 12/340", 12340.0, "unknown", "slash"),
        ("Design Ch. 116+670", 116670.0, "design", "plus"),
        ("Existing Ch. 118+745", 118745.0, "existing", "plus"),
        ("CH. 117+445.17", 117445.17, "unknown", "plus"),
        ("116+670.00m", 116670.0, "unknown", "plus"),
        ("172+900 km", 172900.0, "unknown", "plus"),
        ("Ch.\n150+250", 150250.0, "unknown", "plus"),
        ("116+670 (GJ/MH Border)", 116670.0, "unknown", "plus"),
        ("Ch. 151/500", 151500.0, "unknown", "slash"),
        ("Km 56.355", 56355.0, "unknown", "decimal_km"),
        ("56.228 km", 56228.0, "unknown", "decimal_km"),
        ("117585", 117585.0, "unknown", "bare_meters"),
        ("117089.59", 117089.59, "unknown", "bare_meters"),
        ("3350 Mtr", 3350.0, "unknown", "meters"),
        ("8,920 mtrs", 8920.0, "unknown", "meters"),
        ("Proposed Ch. 130+250", 130250.0, "design", "plus"),
        ("Ex. Ch. 122+800", 122800.0, "existing", "plus"),
        ("0+000", 0.0, "unknown", "plus"),
    ],
)
def test_chainage_valid_strings(
    raw: str, expected_m: float, expected_basis: str, expected_kind: str
) -> None:
    res = parse_chainage(raw)
    assert res.ok is True
    assert res.meters == pytest.approx(expected_m, abs=1e-3)
    assert res.basis == expected_basis
    assert res.format_kind == expected_kind
    assert res.raw_text == raw


def test_chainage_numeric_inputs_and_context_basis() -> None:
    r1 = parse_chainage(130250, context_basis="design", default_unit="m")
    assert r1.ok and r1.meters == 130250.0 and r1.basis == "design" and r1.formatted == "130+250"

    r2 = parse_chainage(12.34, context_basis="existing", default_unit="km")
    assert r2.ok and r2.meters == 12340.0 and r2.basis == "existing" and r2.formatted == "12+340"

    r3 = parse_chainage("116+670", context_basis="design")
    assert r3.ok and r3.basis == "design"


def test_format_chainage() -> None:
    assert format_chainage(116670.0) == "116+670"
    assert format_chainage(117445.17) == "117+445.17"
    assert format_chainage(0.0) == "0+000"


# --- 2. Chainage ranges (4 cases) ---


@pytest.mark.parametrize(
    ("raw", "start_m", "end_m", "length_m", "basis"),
    [
        ("Design Ch. 116+670 to Design Ch. 172+900", 116670.0, 172900.0, 56230.0, "design"),
        ("Existing Ch. 118+745 - 122+800", 118745.0, 122800.0, 4055.0, "existing"),
        ("130+440 to 131+060", 130440.0, 131060.0, 620.0, "unknown"),
    ],
)
def test_chainage_range_valid(
    raw: str, start_m: float, end_m: float, length_m: float, basis: str
) -> None:
    rr = parse_chainage_range(raw)
    assert rr.ok is True
    assert rr.start is not None and rr.start.meters == start_m
    assert rr.end is not None and rr.end.meters == end_m
    assert rr.length_m == length_m
    assert rr.start.basis == basis


def test_chainage_range_malformed() -> None:
    rr = parse_chainage_range("not a range")
    assert rr.ok is False and rr.error == "no_range_separator"


# --- 3. Malformed chainage inputs MUST return structured failure, never raise (18 cases) ---


@pytest.mark.parametrize(
    "bad_input",
    [
        None,
        "",
        "   ",
        "-",
        "Nil",
        "N/A",
        "#REF!",
        "#VALUE!",
        "#N/A",
        "100 A",
        "400 A",
        "12+1500",
        "-12+340",
        "12+34+56",
        "abc+def",
        "12",
        True,
        float("nan"),
        float("inf"),
        -500.0,
    ],
)
def test_chainage_malformed_returns_structured_failure(bad_input: object) -> None:
    res = parse_chainage(bad_input)
    assert res.ok is False
    assert res.meters is None
    assert res.error is not None and len(res.error) > 0


# --- 4. Unit normalization & quantity parsing (12 cases) ---


@pytest.mark.parametrize(
    ("raw", "expected_val", "expected_unit"),
    [
        ("300 mm", 0.3, "m"),
        ("150 cm", 1.5, "m"),
        ("18.0 metre", 18.0, "m"),
        ("56.228 km", 56228.0, "m"),
        ("1069411.07 Sqmt", 1069411.07, "sq.m"),
        ("69.32 Hectare", 693200.0, "sq.m"),
        ("582,907.22 Cum", 582907.22, "cu.m"),
        ("2500 kg", 2.5, "MT"),
        ("12o", 12.0, "deg"),
        ("80 km/h", 80.0, "kmph"),
        ("07 Nos.", 7.0, "Nos"),
        ("7%", 7.0, "%"),
    ],
)
def test_parse_quantity_with_unit(raw: str, expected_val: float, expected_unit: str) -> None:
    res = parse_quantity_with_unit(raw)
    assert res.ok is True
    assert res.canonical_value == pytest.approx(expected_val, rel=1e-4)
    assert res.canonical_unit == expected_unit


def test_quantity_malformed_never_raises() -> None:
    for bad in [None, "", "Nil", "#REF!", "12 foo_unit", True, float("nan")]:
        res = parse_quantity_with_unit(bad)
        assert res.ok is False and res.error is not None
    assert normalize_unit_name("Cu.m.")[0] == "cu.m"
    assert normalize_unit_name("unknown_xyz")[0] is None


# --- 5. Span arrangement parsing (7 cases) ---


@pytest.mark.parametrize(
    ("raw", "count", "total_span", "max_span", "height"),
    [
        ("3 x 20.0 m", 3, 60.0, 20.0, None),
        ("1 x 12", 1, 12.0, 12.0, None),
        ("4x35 + 8x30", 12, 380.0, 35.0, None),
        ("1x20, 1x32, 1x20", 3, 72.0, 32.0, None),
        ("2 x 3.0 x 3.0", 2, 6.0, 3.0, 3.0),
        ("1 x 1200 mm", 1, 1.2, 1.2, None),
    ],
)
def test_parse_span_arrangement_valid(
    raw: str, count: int, total_span: float, max_span: float, height: float | None
) -> None:
    res = parse_span_arrangement(raw)
    assert res.ok is True
    assert res.span_count == count
    assert res.total_span_m == pytest.approx(total_span, abs=1e-3)
    assert res.max_span_m == pytest.approx(max_span, abs=1e-3)
    assert res.height_m == height


def test_parse_span_arrangement_malformed() -> None:
    for bad in [None, "", "-", "Nil", "no span", "0 x 10"]:
        res = parse_span_arrangement(bad)
        assert res.ok is False and res.error is not None


# --- 6. Structure taxonomy normalization & similarity (12 cases) ---


@pytest.mark.parametrize(
    ("raw", "expected_canon", "expected_family"),
    [
        ("Major Bridge", "major_bridge", "bridge"),
        ("MJB", "major_bridge", "bridge"),
        ("Minor Bridges", "minor_bridge", "bridge"),
        ("Box Culvert", "box_culvert", "culvert"),
        ("HPC", "pipe_culvert", "culvert"),
        ("NP-4 Pipe Culvert", "pipe_culvert", "culvert"),
        ("Vehicular Underpass (VUP)", "vup", "underpass"),
        ("Light Vehicle Underpasses (LVUP)", "lvup", "underpass"),
        ("Smaller Vehicular Underpass", "svup", "underpass"),
        ("Cattle/ Pedestrian Underpasses (PUP)", "pup", "underpass"),
        ("Fly Over", "flyover", "grade_separator"),
        ("FOB/ Skywalks", "fob", "pedestrian_crossing"),
    ],
)
def test_taxonomy_normalization(raw: str, expected_canon: str, expected_family: str) -> None:
    res = normalize_structure_type(raw)
    assert res.ok is True
    assert res.canonical_type == expected_canon
    assert res.family == expected_family


def test_taxonomy_similarity_and_malformed() -> None:
    assert structure_type_similarity("VUP", "Vehicular Underpass") == 1.0
    assert structure_type_similarity("VUP", "LVUP") == 0.5
    assert structure_type_similarity("Box Culvert", "Pipe Culvert") == 0.5
    assert structure_type_similarity("Major Bridge", "Box Culvert") == 0.0
    assert normalize_structure_type(None).ok is False
    assert normalize_structure_type("Completely Unknown Widget").ok is False
