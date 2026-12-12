"""M3 Extraction pipeline orchestrator."""

from __future__ import annotations

from dprsentinel.config import load_profile
from dprsentinel.extract.alignment import extract_alignment_curves
from dprsentinel.extract.boq import extract_boq
from dprsentinel.extract.drawings import extract_drawing_text_facts
from dprsentinel.extract.project_params import extract_project_params_and_tcs
from dprsentinel.extract.structures import extract_structures_and_summaries
from dprsentinel.store.db import CanonicalStore


def run_extraction(
    store: CanonicalStore,
    *,
    profile_name: str = "default",
) -> dict[str, int]:
    """Run all deterministic extractors over ingested elements in CanonicalStore."""
    profile = load_profile(profile_name)

    # Clear derived extraction tables so extraction is idempotent
    for tbl in (
        "structures",
        "structure_summaries",
        "project_params",
        "boq_items",
        "tcs_sections",
        "alignment_curves",
    ):
        store.conn.execute(f"DELETE FROM {tbl}")
    store.conn.commit()

    structures, summaries = extract_structures_and_summaries(store, profile)
    params, tcs_rows = extract_project_params_and_tcs(store, profile)
    drw_params = extract_drawing_text_facts(store, profile)
    boq_rows = extract_boq(store, profile)
    curves = extract_alignment_curves(store, profile)

    return {
        "structures": len(structures),
        "structure_summaries": len(summaries),
        "project_params": len(params) + len(drw_params),
        "tcs_sections": len(tcs_rows),
        "boq_items": len(boq_rows),
        "alignment_curves": len(curves),
    }
