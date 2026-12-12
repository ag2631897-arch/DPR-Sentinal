"""Unit normalization and span-arrangement parsing (M2).

Harmonizes length, area, volume, mass, count, angle, and span arrangements while
keeping original strings alongside canonical values and never raising on malformed input.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

# Canonical unit map: alias -> (canonical_unit, multiplier_to_canonical)
_UNIT_MAP: dict[str, tuple[str, float]] = {
    # Length -> m
    "mm": ("m", 0.001),
    "millimeter": ("m", 0.001),
    "millimeters": ("m", 0.001),
    "millimetre": ("m", 0.001),
    "millimetres": ("m", 0.001),
    "cm": ("m", 0.01),
    "centimeter": ("m", 0.01),
    "centimeters": ("m", 0.01),
    "centimetre": ("m", 0.01),
    "centimetres": ("m", 0.01),
    "m": ("m", 1.0),
    "mtr": ("m", 1.0),
    "mtrs": ("m", 1.0),
    "meter": ("m", 1.0),
    "meters": ("m", 1.0),
    "metre": ("m", 1.0),
    "metres": ("m", 1.0),
    "rm": ("m", 1.0),
    "rmt": ("m", 1.0),
    "r.m.": ("m", 1.0),
    "running meter": ("m", 1.0),
    "running metre": ("m", 1.0),
    "km": ("m", 1000.0),
    "kms": ("m", 1000.0),
    "kilometer": ("m", 1000.0),
    "kilometers": ("m", 1000.0),
    "kilometre": ("m", 1000.0),
    "kilometres": ("m", 1000.0),
    # Area -> sq.m
    "sqm": ("sq.m", 1.0),
    "sq.m": ("sq.m", 1.0),
    "sq.m.": ("sq.m", 1.0),
    "sqmt": ("sq.m", 1.0),
    "sq.mt": ("sq.m", 1.0),
    "sq.mt.": ("sq.m", 1.0),
    "sq m": ("sq.m", 1.0),
    "m2": ("sq.m", 1.0),
    "m²": ("sq.m", 1.0),
    "ha": ("sq.m", 10000.0),
    "hect": ("sq.m", 10000.0),
    "hectare": ("sq.m", 10000.0),
    "hectares": ("sq.m", 10000.0),
    # Volume -> cu.m
    "cum": ("cu.m", 1.0),
    "cu.m": ("cu.m", 1.0),
    "cu.m.": ("cu.m", 1.0),
    "cu m": ("cu.m", 1.0),
    "m3": ("cu.m", 1.0),
    "m³": ("cu.m", 1.0),
    "cum.": ("cu.m", 1.0),
    "cft": ("cu.m", 0.0283168),
    # Mass -> MT
    "kg": ("MT", 0.001),
    "kgs": ("MT", 0.001),
    "mt": ("MT", 1.0),
    "m.t.": ("MT", 1.0),
    "tonne": ("MT", 1.0),
    "tonnes": ("MT", 1.0),
    "ton": ("MT", 1.0),
    "tons": ("MT", 1.0),
    # Count -> Nos
    "no": ("Nos", 1.0),
    "no.": ("Nos", 1.0),
    "nos": ("Nos", 1.0),
    "nos.": ("Nos", 1.0),
    "each": ("Nos", 1.0),
    "unit": ("Nos", 1.0),
    "units": ("Nos", 1.0),
    "set": ("set", 1.0),
    "sets": ("set", 1.0),
    "ls": ("LS", 1.0),
    "l.s.": ("LS", 1.0),
    "lumpsum": ("LS", 1.0),
    "lump sum": ("LS", 1.0),
    # Speed -> kmph
    "kmph": ("kmph", 1.0),
    "km/h": ("kmph", 1.0),
    "km/hr": ("kmph", 1.0),
    # Angle -> deg
    "deg": ("deg", 1.0),
    "degree": ("deg", 1.0),
    "degrees": ("deg", 1.0),
    "°": ("deg", 1.0),
    "o": ("deg", 1.0),
    # Percent -> %
    "%": ("%", 1.0),
    "percent": ("%", 1.0),
}

_QTY_UNIT_RE = re.compile(
    r"^\s*(?P<num>-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(?P<unit>[A-Za-z°²³%/.\s]+?)?\s*$"
)
_SPAN_TERM_RE = re.compile(
    r"(?P<count>\d+)\s*[xX×*]\s*(?P<span1>\d+(?:\.\d+)?)"
    r"(?:\s*[xX×*]\s*(?P<span2>\d+(?:\.\d+)?))?"
)


@dataclass(frozen=True)
class UnitResult:
    ok: bool
    raw_value: float | None
    raw_unit: str
    canonical_value: float | None
    canonical_unit: str | None
    raw_text: str
    error: str | None = None


@dataclass(frozen=True)
class SpanTerm:
    count: int
    span_m: float
    height_m: float | None = None


@dataclass(frozen=True)
class SpanResult:
    ok: bool
    terms: tuple[SpanTerm, ...]
    span_count: int | None
    total_span_m: float | None
    max_span_m: float | None
    height_m: float | None
    canonical_str: str | None
    raw_text: str
    error: str | None = None


def normalize_unit_name(unit: Any) -> tuple[str | None, float]:
    """Map raw unit string to (canonical_unit, scale_factor). Returns (None, 1.0) if unknown."""
    if unit is None:
        return None, 1.0
    cleaned = " ".join(str(unit).strip().lower().split())
    if not cleaned:
        return None, 1.0
    if cleaned in _UNIT_MAP:
        return _UNIT_MAP[cleaned]
    # Strip trailing period and retry
    stripped = cleaned.rstrip(".")
    if stripped in _UNIT_MAP:
        return _UNIT_MAP[stripped]
    return None, 1.0


def parse_quantity_with_unit(
    raw: Any,
    *,
    default_unit: str | None = None,
) -> UnitResult:
    """Parse a quantity + optional unit (e.g., '300 mm', '18.0 metre', '12o', '56.228 km')."""
    if raw is None:
        return UnitResult(False, None, "", None, None, "", "empty_input")
    if isinstance(raw, bool):
        return UnitResult(False, None, "", None, None, str(raw), "boolean_input")

    if isinstance(raw, (int, float)):
        if not math.isfinite(raw):
            return UnitResult(False, None, "", None, None, str(raw), "non_finite")
        val = float(raw)
        if default_unit:
            canon_u, factor = normalize_unit_name(default_unit)
            if canon_u:
                return UnitResult(True, val, default_unit, round(val * factor, 6), canon_u, str(raw))
        return UnitResult(True, val, default_unit or "", val, default_unit, str(raw))

    raw_str = str(raw)
    cleaned = " ".join(raw_str.strip().split())
    if not cleaned or cleaned.lower() in {"-", "--", "—", "nil", "n/a", "na"}:
        return UnitResult(False, None, "", None, None, raw_str, "empty_or_nil")
    if cleaned.startswith("#"):
        return UnitResult(False, None, "", None, None, raw_str, f"excel_error:{cleaned}")

    m = _QTY_UNIT_RE.match(cleaned)
    if not m:
        return UnitResult(False, None, "", None, None, raw_str, "unparseable_quantity")

    val = float(m.group("num").replace(",", ""))
    raw_unit = (m.group("unit") or "").strip()
    if not raw_unit and default_unit:
        raw_unit = default_unit

    if not raw_unit:
        return UnitResult(True, val, "", val, None, raw_str)

    canon_u, factor = normalize_unit_name(raw_unit)
    if canon_u is None:
        return UnitResult(False, val, raw_unit, None, None, raw_str, f"unknown_unit:{raw_unit}")

    return UnitResult(
        ok=True,
        raw_value=val,
        raw_unit=raw_unit,
        canonical_value=round(val * factor, 6),
        canonical_unit=canon_u,
        raw_text=raw_str,
    )


def parse_span_arrangement(raw: Any) -> SpanResult:
    """Parse bridge/culvert/underpass span strings like '3 x 20.0 m', '4x35 + 8x30', '1 x 3 x 3'."""
    if raw is None:
        return SpanResult(False, (), None, None, None, None, None, "", "empty_input")
    raw_str = str(raw)
    cleaned = " ".join(raw_str.strip().split())
    if not cleaned or cleaned.lower() in {"-", "--", "—", "nil", "n/a", "na"}:
        return SpanResult(False, (), None, None, None, None, None, raw_str, "empty_or_nil")

    # Detect mm unit for pipe diameters like "1 x 1200 mm"
    is_mm = bool(re.search(r"\bmm\b", cleaned, re.I))
    scale = 0.001 if is_mm else 1.0

    # Remove trailing unit tokens for matching
    matches = list(_SPAN_TERM_RE.finditer(cleaned))
    if not matches:
        return SpanResult(False, (), None, None, None, None, None, raw_str, "unrecognized_span_format")

    terms: list[SpanTerm] = []
    for m in matches:
        cnt = int(m.group("count"))
        s1 = float(m.group("span1")) * scale
        s2_raw = m.group("span2")
        h = float(s2_raw) * scale if s2_raw is not None else None
        if cnt <= 0 or s1 <= 0:
            return SpanResult(False, (), None, None, None, None, None, raw_str, "non_positive_span")
        terms.append(SpanTerm(count=cnt, span_m=round(s1, 3), height_m=round(h, 3) if h is not None else None))

    total_cnt = sum(t.count for t in terms)
    total_span = round(sum(t.count * t.span_m for t in terms), 3)
    max_span = max(t.span_m for t in terms)
    heights = [t.height_m for t in terms if t.height_m is not None]
    height_m = max(heights) if heights else None

    canon_parts = [
        f"{t.count}x{t.span_m:g}" + (f"x{t.height_m:g}" if t.height_m is not None else "")
        for t in terms
    ]
    return SpanResult(
        ok=True,
        terms=tuple(terms),
        span_count=total_cnt,
        total_span_m=total_span,
        max_span_m=max_span,
        height_m=height_m,
        canonical_str=" + ".join(canon_parts),
        raw_text=raw_str,
    )
