"""Normalization utilities for chainage, units, span arrangements, and structure taxonomy."""

from dprsentinel.normalize.chainage import (
    ChainageRangeResult,
    ChainageResult,
    detect_chainage_basis,
    format_chainage,
    parse_chainage,
    parse_chainage_range,
)
from dprsentinel.normalize.taxonomy import (
    TaxonomyResult,
    normalize_structure_type,
    structure_type_similarity,
)
from dprsentinel.normalize.units import (
    SpanResult,
    SpanTerm,
    UnitResult,
    normalize_unit_name,
    parse_quantity_with_unit,
    parse_span_arrangement,
)

__all__ = [
    "ChainageRangeResult",
    "ChainageResult",
    "SpanResult",
    "SpanTerm",
    "TaxonomyResult",
    "UnitResult",
    "detect_chainage_basis",
    "format_chainage",
    "normalize_structure_type",
    "normalize_unit_name",
    "parse_chainage",
    "parse_chainage_range",
    "parse_quantity_with_unit",
    "parse_span_arrangement",
    "structure_type_similarity",
]
