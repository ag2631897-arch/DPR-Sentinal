"""Chainage parser and normalizer (M2).

Converts highway chainage representations to canonical metres while preserving
chainage basis (design vs existing vs unknown) and never raising on malformed input.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Literal

ChainageBasis = Literal["design", "existing", "unknown"]

_EXCEL_ERRORS = {"#REF!", "#VALUE!", "#N/A", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"}
_EMPTY_TOKENS = {"", "-", "--", "—", "–", "nil", "n/a", "na", "none", "null", "tbd"}

_DESIGN_RE = re.compile(r"\b(?:design|des\.?|proposed|prop\.?)\b", re.I)
_EXISTING_RE = re.compile(r"\b(?:existing|exist\.?|ex\.?)\b", re.I)

# Formats:
# 1) Plus notation: "Design Ch. 116+670", "Km 12+340", "12+340", "116+670.00m", "116+670 km"
_PLUS_RE = re.compile(
    r"^(?:(?:design|des\.?|proposed|prop\.?|existing|exist\.?|ex\.?)\s+)?"
    r"(?:(?:ch\.?|chainage|km\.?)\s*)?"
    r"(?P<sign>-?)(?P<km>\d{1,4})\s*\+\s*(?P<m>\d{1,4}(?:\.\d+)?)\s*"
    r"(?P<unit>km|kms|m|mtr|mtrs|meter|meters|metre|metres)?$",
    re.I,
)

# 2) Slash notation: "CH 12/340", "Ch. 151/500", "Km 12/340.5"
_SLASH_RE = re.compile(
    r"^(?:(?:design|des\.?|proposed|prop\.?|existing|exist\.?|ex\.?)\s+)?"
    r"(?:(?:ch\.?|chainage|km\.?)\s*)?"
    r"(?P<sign>-?)(?P<km>\d{1,4})\s*/\s*(?P<m>\d{1,4}(?:\.\d+)?)\s*"
    r"(?P<unit>km|kms|m)?$",
    re.I,
)

# 3) Explicit metres: "12340 m", "12340.5 mtrs", "Ch. 12340 m"
_METERS_RE = re.compile(
    r"^(?:(?:design|des\.?|proposed|prop\.?|existing|exist\.?|ex\.?)\s+)?"
    r"(?:(?:ch\.?|chainage)\s*)?"
    r"(?P<val>-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:m|mtr|mtrs|meter|meters|metre|metres)$",
    re.I,
)

# 4) Explicit km decimal: "Km 12.340", "12.340 km", "Ch. 12.340 km"
_KM_DEC_RE = re.compile(
    r"^(?:(?:design|des\.?|proposed|prop\.?|existing|exist\.?|ex\.?)\s+)?"
    r"(?:(?:ch\.?|chainage)\s*)?"
    r"(?:(?P<pre_km>km\.?)\s*(?P<val1>-?\d+(?:\.\d+)?)"
    r"|(?P<val2>-?\d+(?:\.\d+)?)\s*(?P<post_km>km|kms))$",
    re.I,
)

# 5) Bare numeric: "12.340" or "117585" or "117089.59"
_BARE_NUM_RE = re.compile(
    r"^(?:(?:design|des\.?|proposed|prop\.?|existing|exist\.?|ex\.?)\s+)?"
    r"(?:(?:ch\.?|chainage)\s*)?"
    r"(?P<val>-?\d+(?:,\d{3})*(?:\.\d+)?)$",
    re.I,
)

# Trailing parenthetical notes such as "116+670 (GJ/MH Border)"
_PAREN_NOTE_RE = re.compile(r"\s*\([^)]*\)\s*$")

# Range separator: "116+670 to 172+900", "Ch. 116+670 - Ch. 172+900"
_RANGE_SEP_RE = re.compile(r"\s+(?:to|–|—|-)\s+", re.I)


@dataclass(frozen=True)
class ChainageResult:
    ok: bool
    meters: float | None
    raw_text: str
    basis: ChainageBasis
    format_kind: str
    confidence: float
    error: str | None = None
    formatted: str | None = None


@dataclass(frozen=True)
class ChainageRangeResult:
    ok: bool
    start: ChainageResult | None
    end: ChainageResult | None
    length_m: float | None
    raw_text: str
    error: str | None = None


def format_chainage(meters: float) -> str:
    """Format metres to canonical highway Km+mmm notation (e.g. 116670 -> '116+670')."""
    if meters < 0 or not math.isfinite(meters):
        return f"{meters:.2f} m"
    km = int(meters // 1000)
    rem = meters - km * 1000
    if abs(rem - round(rem)) < 1e-6:
        rem_int = int(round(rem))
        if rem_int == 1000:
            km += 1
            rem_int = 0
        return f"{km}+{rem_int:03d}"
    return f"{km}+{rem:06.2f}"


def detect_chainage_basis(text: str, context_basis: ChainageBasis = "unknown") -> ChainageBasis:
    """Detect whether text refers to design or existing chainage."""
    if _DESIGN_RE.search(text):
        return "design"
    if _EXISTING_RE.search(text):
        return "existing"
    return context_basis


def _fail(raw: str, basis: ChainageBasis, error: str) -> ChainageResult:
    return ChainageResult(
        ok=False,
        meters=None,
        raw_text=raw,
        basis=basis,
        format_kind="invalid",
        confidence=0.0,
        error=error,
        formatted=None,
    )


def parse_chainage(
    raw: Any,
    *,
    context_basis: ChainageBasis = "unknown",
    default_unit: Literal["auto", "km", "m"] = "auto",
    max_valid_meters: float = 5_000_000.0,
) -> ChainageResult:
    """Parse a chainage value into canonical metres. Never raises on malformed input."""
    if raw is None:
        return _fail("", context_basis, "empty_input")

    if isinstance(raw, bool):
        return _fail(str(raw), context_basis, "non_chainage_boolean")

    if isinstance(raw, (int, float)):
        if not math.isfinite(raw):
            return _fail(str(raw), context_basis, "non_finite_number")
        raw_str = str(raw)
        if raw < 0:
            return _fail(raw_str, context_basis, "negative_chainage")
        if default_unit == "km":
            meters = float(raw) * 1000.0
            kind = "decimal_km"
            conf = 0.90
        elif default_unit == "m":
            meters = float(raw)
            kind = "bare_meters"
            conf = 0.92
        else:
            # auto heuristic: values >= 1000 without explicit km unit are metres;
            # values < 1000 with fractional part or small value treated as km with lower confidence
            if raw >= 1000.0:
                meters = float(raw)
                kind = "bare_meters"
                conf = 0.88
            else:
                meters = float(raw) * 1000.0
                kind = "decimal_km"
                conf = 0.78
        if meters > max_valid_meters:
            return _fail(raw_str, context_basis, "exceeds_max_valid_meters")
        return ChainageResult(
            ok=True,
            meters=round(meters, 3),
            raw_text=raw_str,
            basis=context_basis,
            format_kind=kind,
            confidence=conf,
            formatted=format_chainage(round(meters, 3)),
        )

    raw_str = str(raw)
    cleaned = " ".join(raw_str.strip().split())
    basis = detect_chainage_basis(cleaned, context_basis)

    if cleaned.upper() in _EXCEL_ERRORS:
        return _fail(raw_str, basis, f"excel_error:{cleaned.upper()}")

    if cleaned.lower() in _EMPTY_TOKENS:
        return _fail(raw_str, basis, "empty_or_nil")

    # Strip trailing parenthetical location annotations like "(GJ/MH Border)"
    core = _PAREN_NOTE_RE.sub("", cleaned).strip()
    if not core:
        return _fail(raw_str, basis, "empty_after_strip")

    # 1. Plus notation (Km 12+340, 116+670, 116+670.00m)
    m = _PLUS_RE.match(core)
    if m:
        if m.group("sign") == "-":
            return _fail(raw_str, basis, "negative_chainage")
        km_val = int(m.group("km"))
        m_val = float(m.group("m"))
        if m_val >= 1000.0:
            return _fail(raw_str, basis, "meters_component_out_of_range")
        meters = round(km_val * 1000.0 + m_val, 3)
        if meters > max_valid_meters:
            return _fail(raw_str, basis, "exceeds_max_valid_meters")
        return ChainageResult(
            ok=True,
            meters=meters,
            raw_text=raw_str,
            basis=basis,
            format_kind="plus",
            confidence=0.99,
            formatted=format_chainage(meters),
        )

    # 2. Slash notation (CH 12/340, Ch. 151/500)
    m = _SLASH_RE.match(core)
    if m:
        if m.group("sign") == "-":
            return _fail(raw_str, basis, "negative_chainage")
        km_val = int(m.group("km"))
        m_val = float(m.group("m"))
        if m_val >= 1000.0:
            return _fail(raw_str, basis, "meters_component_out_of_range")
        meters = round(km_val * 1000.0 + m_val, 3)
        if meters > max_valid_meters:
            return _fail(raw_str, basis, "exceeds_max_valid_meters")
        return ChainageResult(
            ok=True,
            meters=meters,
            raw_text=raw_str,
            basis=basis,
            format_kind="slash",
            confidence=0.95,
            formatted=format_chainage(meters),
        )

    # 3. Explicit metres (12340 m, 12340.5 mtrs)
    m = _METERS_RE.match(core)
    if m:
        val = float(m.group("val").replace(",", ""))
        if val < 0:
            return _fail(raw_str, basis, "negative_chainage")
        if val > max_valid_meters:
            return _fail(raw_str, basis, "exceeds_max_valid_meters")
        meters = round(val, 3)
        return ChainageResult(
            ok=True,
            meters=meters,
            raw_text=raw_str,
            basis=basis,
            format_kind="meters",
            confidence=0.97,
            formatted=format_chainage(meters),
        )

    # 4. Explicit decimal km (Km 12.340, 12.340 km)
    m = _KM_DEC_RE.match(core)
    if m:
        val_str = m.group("val1") or m.group("val2")
        val = float(val_str)
        if val < 0:
            return _fail(raw_str, basis, "negative_chainage")
        meters = round(val * 1000.0, 3)
        if meters > max_valid_meters:
            return _fail(raw_str, basis, "exceeds_max_valid_meters")
        return ChainageResult(
            ok=True,
            meters=meters,
            raw_text=raw_str,
            basis=basis,
            format_kind="decimal_km",
            confidence=0.96,
            formatted=format_chainage(meters),
        )

    # 5. Bare number (e.g., "12.340" or "117585")
    m = _BARE_NUM_RE.match(core)
    if m:
        val_raw = m.group("val").replace(",", "")
        val = float(val_raw)
        if val < 0:
            return _fail(raw_str, basis, "negative_chainage")
        if default_unit == "km":
            meters = round(val * 1000.0, 3)
            kind = "decimal_km"
            conf = 0.88
        elif default_unit == "m":
            meters = round(val, 3)
            kind = "bare_meters"
            conf = 0.90
        else:
            if val >= 1000.0:
                meters = round(val, 3)
                kind = "bare_meters"
                conf = 0.86
            elif "." in val_raw:
                meters = round(val * 1000.0, 3)
                kind = "decimal_km"
                conf = 0.82
            else:
                # Ambiguous small bare integer like "12" or "320" without unit
                return _fail(raw_str, basis, "ambiguous_bare_small_integer")
        if meters > max_valid_meters:
            return _fail(raw_str, basis, "exceeds_max_valid_meters")
        return ChainageResult(
            ok=True,
            meters=meters,
            raw_text=raw_str,
            basis=basis,
            format_kind=kind,
            confidence=conf,
            formatted=format_chainage(meters),
        )

    return _fail(raw_str, basis, "unrecognized_chainage_format")


def parse_chainage_range(
    raw: Any,
    *,
    context_basis: ChainageBasis = "unknown",
    default_unit: Literal["auto", "km", "m"] = "auto",
) -> ChainageRangeResult:
    """Parse a chainage range such as 'Design Ch. 116+670 to Design Ch. 172+900'."""
    if raw is None:
        return ChainageRangeResult(False, None, None, None, "", "empty_input")
    raw_str = str(raw)
    cleaned = " ".join(raw_str.strip().split())
    parts = _RANGE_SEP_RE.split(cleaned, maxsplit=1)
    if len(parts) != 2:
        return ChainageRangeResult(False, None, None, None, raw_str, "no_range_separator")

    inherited_basis = detect_chainage_basis(cleaned, context_basis)
    c1 = parse_chainage(parts[0], context_basis=inherited_basis, default_unit=default_unit)
    c2 = parse_chainage(parts[1], context_basis=c1.basis if c1.basis != "unknown" else inherited_basis, default_unit=default_unit)
    if not c1.ok or not c2.ok or c1.meters is None or c2.meters is None:
        return ChainageRangeResult(False, c1, c2, None, raw_str, "range_endpoint_parse_failed")
    return ChainageRangeResult(
        ok=True,
        start=c1,
        end=c2,
        length_m=round(c2.meters - c1.meters, 3),
        raw_text=raw_str,
        error=None,
    )
