"""Thin CAD drawing text-layer prototype extractor (M3).

Explicitly labeled as prototype (`cad_text_layer_prototype`) per build plan scope:
extracts title-block TCS codes and chainage callouts from vector PDF text layers only.
"""

from __future__ import annotations

import json
import re
from typing import Any

from dprsentinel.extract.table_utils import make_evidence_dict
from dprsentinel.store.db import CanonicalStore

_TCS_CODE_RE = re.compile(r"\bTCS[-\s]*(\d+[A-Z]?)\b", re.I)


def extract_drawing_text_facts(
    store: CanonicalStore,
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract thin drawing text-layer metadata (TCS codes / title blocks) into project_params."""
    params: list[dict[str, Any]] = []
    seq = 0
    seen_codes: set[tuple[str, str]] = set()

    for doc in store.get_documents():
        if doc["ext"] != ".pdf" or doc["role"] != "drawings":
            continue
        doc_id = doc["doc_id"]
        doc_name = doc["doc_name"]

        for row in store.conn.execute(
            "SELECT page, locator, bbox_json, raw_text FROM elements WHERE doc_id = ? AND element_type = 'text_block'",
            (doc_id,),
        ).fetchall():
            txt = " ".join(str(row["raw_text"]).split())
            for m in _TCS_CODE_RE.finditer(txt):
                code = f"TCS-{m.group(1).upper()}"
                key = (doc_id, code)
                if key in seen_codes:
                    continue
                seen_codes.add(key)
                seq += 1
                bbox = json.loads(row["bbox_json"]) if row["bbox_json"] else None
                ev = {
                    "drawing_tcs_code": make_evidence_dict(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        field_name="drawing_tcs_code",
                        extracted_value=code,
                        raw_text=txt[:200],
                        locator=str(row["locator"]),
                        page=int(row["page"]),
                        bbox=bbox,
                        extraction_method="cad_text_layer_prototype",
                        extraction_confidence=0.80,
                    )
                }
                params.append(
                    {
                        "param_id": f"DRW-{seq:05d}",
                        "doc_id": doc_id,
                        "doc_role": "drawings",
                        "source_section": f"Drawing Page {row['page']} (text-layer prototype)",
                        "param_name": "drawing_tcs_code",
                        "value_num": None,
                        "value_text": code,
                        "unit": None,
                        "raw_text": txt[:200],
                        "evidence_json": json.dumps(ev, ensure_ascii=False),
                        "extraction_method": "cad_text_layer_prototype",
                        "extraction_confidence": 0.80,
                    }
                )

    store.insert_project_params(params)
    return params
