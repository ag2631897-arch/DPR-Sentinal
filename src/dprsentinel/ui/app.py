"""DPR-Sentinel — Streamlit Officer Review Interface (M7).

Run via:
  streamlit run src/dprsentinel/ui/app.py -- --db out/dprsentinel.db --out-dir out
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile
from collections import Counter

import streamlit as st

from dprsentinel.extract import run_extraction
from dprsentinel.ingest import ingest_directory
from dprsentinel.llm import get_llm_mode
from dprsentinel.match import run_matching
from dprsentinel.observe import (
    check_grounding,
    export_findings_json,
    export_findings_xlsx,
    validate_and_generate_findings,
)
from dprsentinel.schemas import MACHINE_BANNER, EvidenceRecord, Finding
from dprsentinel.store.db import CanonicalStore
from dprsentinel.ui.helpers import (
    build_findings_dataframe,
    get_excel_cell_context,
    parse_row_from_cell_ref,
    render_evidence_pdf_png,
)
from dprsentinel.validate import load_rule_pack


def _parse_cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--db", default="out/dprsentinel.db")
    parser.add_argument("--out-dir", default="out")
    parser.add_argument("--data-dir", default="data")
    args, _ = parser.parse_known_args(sys.argv[1:])
    return args


@st.cache_data(show_spinner=False, max_entries=64)
def _cached_render_pdf(db_path: str, doc_id: str, page: int, bbox_tuple: tuple[float, ...] | None) -> bytes | None:
    with CanonicalStore(db_path) as store:
        return render_evidence_pdf_png(store, doc_id, page, list(bbox_tuple) if bbox_tuple else None, dpi=145)


def _severity_badge(sev: str) -> str:
    colors = {
        "Critical": ("#991B1B", "#FEE2E2"),
        "Major": ("#9A3412", "#FFEDD5"),
        "Minor": ("#854D0E", "#FEF9C3"),
        "Advisory": ("#075985", "#E0F2FE"),
    }
    fg, bg = colors.get(sev, ("#1F2937", "#F3F4F6"))
    return (
        f"<span style='background:{bg};color:{fg};padding:3px 10px;border-radius:12px;"
        f"font-weight:700;font-size:0.85rem;border:1px solid {fg}33;'>{sev}</span>"
    )


def _status_badge(status: str) -> str:
    colors = {
        "pending": ("#374151", "#F3F4F6"),
        "accepted": ("#166534", "#DCFCE7"),
        "rejected": ("#991B1B", "#FEE2E2"),
        "edited": ("#1E40AF", "#DBEAFE"),
    }
    fg, bg = colors.get(status, ("#374151", "#F3F4F6"))
    return (
        f"<span style='background:{bg};color:{fg};padding:3px 10px;border-radius:12px;"
        f"font-weight:600;font-size:0.82rem;text-transform:uppercase;'>{status}</span>"
    )


def _render_evidence_card(store: CanonicalStore, db_path: str, ev: EvidenceRecord, side_label: str) -> None:
    st.markdown(f"#### {side_label}: `{ev.doc_id}` — {ev.doc_name}")
    loc_str = f"Page {ev.page}" if ev.page is not None else f"Sheet `{ev.sheet}` / Cell `{ev.cell}`"
    st.caption(f"{loc_str}  |  Locator: **{ev.locator}**  |  Method: `{ev.extraction_method}`  |  Confidence: `{ev.extraction_confidence:.2f}`")

    col_a, col_b = st.columns(2)
    col_a.metric("Extracted Value", str(ev.extracted_value))
    col_b.metric("Field", ev.field)
    st.code(ev.raw_text, language=None)

    if ev.page is not None and isinstance(ev.page, int):
        bbox_tup = tuple(ev.bbox) if ev.bbox else None
        png = _cached_render_pdf(db_path, ev.doc_id, ev.page, bbox_tup)
        if png:
            st.image(
                png,
                caption=f"{ev.doc_name} — Page {ev.page} (highlighted provenance region)",
                use_container_width=True,
            )
        else:
            st.info("PDF source page preview unavailable on this host.")
    elif ev.sheet is not None:
        r_num = parse_row_from_cell_ref(ev.cell)
        if r_num is not None:
            ctx_df = get_excel_cell_context(store, ev.doc_id, ev.sheet, r_num, radius=3)
            if not ctx_df.empty:
                st.caption(f"Excel context around `{ev.sheet}!{ev.cell}` (target row marked with `>>`):")
                st.dataframe(ctx_df, use_container_width=True, hide_index=True)


def main() -> None:
    args = _parse_cli_args()
    db_path = pathlib.Path(args.db)
    out_dir = pathlib.Path(args.out_dir)
    data_dir = pathlib.Path(args.data_dir)

    st.set_page_config(
        page_title="DPR-Sentinel — NHAI DPR Review Assistant",
        page_icon="🛣️",
        layout="wide",
    )

    # Persistent Hard Rule 6 Banner — always visible on every view
    st.markdown(
        f"""
        <div style="background-color:#FEF3C7;border-left:6px solid #D97706;padding:10px 16px;
                    border-radius:4px;margin-bottom:14px;color:#78350F;font-weight:700;font-size:0.98rem;">
            ⚠️ {MACHINE_BANNER} &nbsp;|&nbsp; Deterministic-first validation &nbsp;|&nbsp; LLM_MODE={get_llm_mode()}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.title("DPR-Sentinel — Evidence-Linked Highway DPR Review Workbench")

    # Sidebar controls
    with st.sidebar:
        st.header("Pipeline & Controls")
        st.caption(f"Canonical DB: `{db_path}`")
        st.caption(f"LLM Mode: `{get_llm_mode()}` (offline default)")

        if st.button("Re-run Extraction & Validation", use_container_width=True, type="primary"):
            if not db_path.is_file():
                st.error("Canonical DB not found. Run ingestion first.")
            else:
                with st.spinner("Running deterministic extract -> match -> validate -> observe..."):
                    with CanonicalStore(db_path) as store:
                        run_extraction(store)
                        run_matching(store)
                        findings_new, stats_new = validate_and_generate_findings(store)
                        export_findings_json(findings_new, out_dir / "findings.json", rule_pack_version=stats_new["rule_pack_version"])
                        export_findings_xlsx(findings_new, out_dir / "findings.xlsx", rule_pack_version=stats_new["rule_pack_version"])
                st.success(f"Validation complete: {stats_new['total_findings']} findings.")
                st.rerun()

        with st.expander("Ingest New DPR Files (Upload)"):
            uploaded = st.file_uploader(
                "Upload PDF schedules/reports or XLSX BOQs",
                type=["pdf", "xlsx"],
                accept_multiple_files=True,
            )
            if uploaded and st.button("Ingest & Validate Uploaded Package", use_container_width=True):
                with st.spinner("Ingesting uploaded copies (read-only) and validating..."):
                    with tempfile.TemporaryDirectory() as td:
                        td_path = pathlib.Path(td)
                        for uf in uploaded:
                            (td_path / uf.name).write_bytes(uf.getvalue())
                        with CanonicalStore(db_path) as store:
                            ingest_directory(td_path, store, out_dir=out_dir)
                            run_extraction(store)
                            run_matching(store)
                            findings_new, stats_new = validate_and_generate_findings(store)
                            export_findings_json(findings_new, out_dir / "findings.json", rule_pack_version=stats_new["rule_pack_version"])
                            export_findings_xlsx(findings_new, out_dir / "findings.xlsx", rule_pack_version=stats_new["rule_pack_version"])
                st.success(f"Processed {len(uploaded)} uploaded file(s) -> {stats_new['total_findings']} findings.")
                st.rerun()

        st.divider()
        st.subheader("Export Review Report")

    if not db_path.is_file():
        st.warning(
            f"No canonical store found at `{db_path}`. Run `python -m dprsentinel demo --data-dir {data_dir} --out-dir {out_dir}` "
            "or upload files in the sidebar."
        )
        return

    with CanonicalStore(db_path) as store:
        docs = store.get_documents()
        counts = store.table_counts()
        findings = store.load_findings()
        rule_pack = load_rule_pack()

        # Generate fresh export buffers reflecting latest officer decisions
        with tempfile.TemporaryDirectory() as exp_td:
            exp_json_path = export_findings_json(
                findings,
                pathlib.Path(exp_td) / "findings.json",
                llm_mode=get_llm_mode(),
                rule_pack_version=rule_pack.version,
            )
            exp_xlsx_path = export_findings_xlsx(
                findings,
                pathlib.Path(exp_td) / "findings.xlsx",
                llm_mode=get_llm_mode(),
                rule_pack_version=rule_pack.version,
            )
            json_bytes = exp_json_path.read_bytes()
            xlsx_bytes = exp_xlsx_path.read_bytes()

        with st.sidebar:
            st.download_button(
                "Download Review Report (.xlsx)",
                data=xlsx_bytes,
                file_name="dpr_sentinel_review_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            st.download_button(
                "Download Findings Schema v1.0 (.json)",
                data=json_bytes,
                file_name="dpr_sentinel_findings.json",
                mime="application/json",
                use_container_width=True,
            )

        # Top KPI Dashboard
        sev_counts = Counter(f.severity for f in findings)
        rev_counts = Counter(f.review.status for f in findings)
        total_pages = sum(int(d["page_count"]) for d in docs)

        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("Documents / Pages", f"{len(docs)} / {total_pages}")
        k2.metric("Structures / BOQ", f"{counts['structures']} / {counts['boq_items']}")
        k3.metric("Critical", sev_counts.get("Critical", 0))
        k4.metric("Major", sev_counts.get("Major", 0))
        k5.metric("Minor / Advisory", f"{sev_counts.get('Minor', 0)} / {sev_counts.get('Advisory', 0)}")
        k6.metric("Reviewed", f"{len(findings) - rev_counts.get('pending', 0)} / {len(findings)}")

        tab_review, tab_extract, tab_rules, tab_bench = st.tabs(
            [
                f"Findings Review ({len(findings)})",
                "Extraction Report",
                f"Rule Pack (v{rule_pack.version})",
                "Accuracy & Benchmark",
            ]
        )

        # ================================================================
        # TAB 1: FINDINGS TABLE + SIDE-BY-SIDE EVIDENCE + OFFICER REVIEW
        # ================================================================
        with tab_review:
            if not findings:
                st.info("No findings in store.")
            else:
                fc1, fc2, fc3, fc4 = st.columns([2, 2, 2, 3])
                sev_opts = ["Critical", "Major", "Minor", "Advisory"]
                cat_opts = sorted({f.category for f in findings})
                stat_opts = ["pending", "accepted", "rejected", "edited"]

                sel_sevs = fc1.multiselect("Severity", sev_opts, default=sev_opts)
                sel_cats = fc2.multiselect("Category", cat_opts, default=cat_opts)
                sel_stats = fc3.multiselect("Review Status", stat_opts, default=stat_opts)
                search_q = fc4.text_input("Search title / rule / statement / chainage", "")

                filtered: list[Finding] = [
                    f
                    for f in findings
                    if f.severity in sel_sevs
                    and f.category in sel_cats
                    and f.review.status in sel_stats
                    and (
                        not search_q.strip()
                        or search_q.strip().lower()
                        in f"{f.id} {f.rule_id} {f.title} {f.statement}".lower()
                    )
                ]

                df = build_findings_dataframe(filtered)
                st.dataframe(df, use_container_width=True, hide_index=True, height=280)

                if not filtered:
                    st.info("No findings match the current filter criteria.")
                else:
                    st.divider()
                    options = [f"{f.id} [{f.severity}] ({f.rule_id}) — {f.title}" for f in filtered]
                    sel_idx = st.selectbox(
                        "Inspect Finding & Side-by-Side Evidence",
                        range(len(filtered)),
                        format_func=lambda i: options[i],
                    )
                    active: Finding = filtered[sel_idx]

                    # Header Badges
                    g_res = check_grounding(active.statement, active.evidence, active.requirement, active.computed)
                    ground_tag = "✅ 100% Grounded" if g_res.ok else f"⚠️ Ungrounded: {g_res.ungrounded_tokens}"
                    expert_warn = ""
                    if active.rule_id.startswith("GD-") and not active.requirement.verified_by_expert:
                        expert_warn = (
                            "&nbsp;&nbsp;<span style='background:#FEF3C7;color:#92400E;padding:3px 10px;"
                            "border-radius:12px;font-weight:700;font-size:0.82rem;'>"
                            "⚠️ Rule awaiting expert verification</span>"
                        )

                    st.markdown(
                        f"### {active.id} — {active.title}<br/>"
                        f"{_severity_badge(active.severity)} &nbsp; "
                        f"{_status_badge(active.review.status)} &nbsp; "
                        f"<code>{active.rule_id}</code> (pack v{active.rule_pack_version}) &nbsp;|&nbsp; "
                        f"Confidence: <b>{active.confidence:.2f}</b> &nbsp;|&nbsp; "
                        f"Text: <code>{active.text_source}</code> &nbsp;|&nbsp; {ground_tag}"
                        f"{expert_warn}",
                        unsafe_allow_html=True,
                    )

                    col_stmt, col_req = st.columns([3, 2])
                    with col_stmt:
                        st.markdown("**Observation Statement**")
                        st.info(active.statement)
                        st.markdown("**Suggested Compliance Action**")
                        st.success(active.suggested_action)
                    with col_req:
                        st.markdown("**Requirement & Computed Delta**")
                        req_src = active.requirement.source or "Internal cross-document consistency"
                        req_cl = active.requirement.clause or "N/A (pure consistency / arithmetic check)"
                        st.markdown(f"- **Source:** {req_src}")
                        st.markdown(f"- **Clause:** {req_cl}")
                        st.markdown(
                            f"- **Verified by Domain Expert:** "
                            f"{'Yes' if active.requirement.verified_by_expert else 'No (awaiting expert sign-off)'}"
                        )
                        if active.computed:
                            st.json(active.computed, expanded=True)

                    # Side-by-Side Evidence Viewer
                    st.markdown("### Source Evidence")
                    if len(active.evidence) >= 2:
                        ev_cols = st.columns(2)
                        with ev_cols[0]:
                            _render_evidence_card(store, str(db_path), active.evidence[0], "Evidence A")
                        with ev_cols[1]:
                            _render_evidence_card(store, str(db_path), active.evidence[1], "Evidence B")
                        if len(active.evidence) > 2:
                            with st.expander(f"Additional Evidence Items ({len(active.evidence) - 2})"):
                                for extra_i, extra_ev in enumerate(active.evidence[2:], start=3):
                                    _render_evidence_card(store, str(db_path), extra_ev, f"Evidence {extra_i}")
                    else:
                        _render_evidence_card(store, str(db_path), active.evidence[0], "Evidence")

                    # Officer Review Actions
                    st.divider()
                    st.markdown("### Officer Review Decision")
                    rc1, rc2 = st.columns([2, 3])
                    officer_name = rc1.text_input(
                        "Reviewing Officer",
                        value=active.review.reviewed_by or "NHAI Appraisal Officer",
                        key=f"officer_{active.id}",
                    )
                    comment = rc2.text_area(
                        "Officer Observation / Comment",
                        value=active.review.officer_comment,
                        height=78,
                        key=f"comment_{active.id}",
                    )

                    b1, b2, b3, b4 = st.columns(4)
                    if b1.button("✅ Accept Finding", key=f"acc_{active.id}", use_container_width=True, type="primary"):
                        store.update_review(active.id, "accepted", comment, officer_name)
                        st.toast(f"Marked {active.id} as Accepted")
                        st.rerun()
                    if b2.button("✏️ Save Edited Comment", key=f"edt_{active.id}", use_container_width=True):
                        store.update_review(active.id, "edited", comment, officer_name)
                        st.toast(f"Saved edited comment on {active.id}")
                        st.rerun()
                    if b3.button("❌ Reject (False Positive)", key=f"rej_{active.id}", use_container_width=True):
                        store.update_review(active.id, "rejected", comment, officer_name)
                        st.toast(f"Marked {active.id} as Rejected")
                        st.rerun()
                    if b4.button("↩️ Reset Pending", key=f"rst_{active.id}", use_container_width=True):
                        store.update_review(active.id, "pending", comment, officer_name)
                        st.toast(f"Reset {active.id} to Pending")
                        st.rerun()

                    if active.review.reviewed_at:
                        st.caption(
                            f"Last updated by **{active.review.reviewed_by}** at `{active.review.reviewed_at.isoformat()}`"
                        )

        # ================================================================
        # TAB 2: EXTRACTION REPORT (Hard Rule 7)
        # ================================================================
        with tab_extract:
            st.subheader("Ingested Documents & Provenance Store")
            st.dataframe(
                [
                    {
                        "Doc ID": d["doc_id"],
                        "Document": d["doc_name"],
                        "Role": d["role"],
                        "Pages/Sheets": d["page_count"],
                        "Digital": d["digital_pages"],
                        "Scanned/Low-Text": d["scanned_pages"],
                        "CAD Sheet": "Yes" if d["is_cad_drawing"] else "No",
                        "Size (MB)": round(d["size_bytes"] / (1024 * 1024), 2),
                    }
                    for d in docs
                ],
                use_container_width=True,
                hide_index=True,
            )
            rep_file = out_dir / "extraction_report.json"
            if rep_file.is_file():
                rep = json.loads(rep_file.read_text(encoding="utf-8"))
                st.caption(
                    f"Ingestion throughput: **{rep.get('throughput_pages_per_min')} pages/min** "
                    f"({rep.get('total_elements')} provenance elements in {rep.get('elapsed_seconds')}s)"
                )
                issues = rep.get("issues", [])
                st.subheader(f"Non-Silently-Dropped Extraction Notes ({len(issues)})")
                if issues:
                    st.dataframe(
                        [
                            {
                                "Doc ID": i["doc_id"],
                                "Document": i["doc_name"],
                                "Page/Sheet": i["page"],
                                "Issue Type": i["issue_type"],
                                "Severity": i["severity"],
                                "Message": i["message"],
                            }
                            for i in issues
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )

        # ================================================================
        # TAB 3: RULE PACK EXPLORER (Hard Rule 2 Transparency)
        # ================================================================
        with tab_rules:
            st.subheader(f"Versioned Rule Pack: `{rule_pack.name}` v{rule_pack.version}")
            st.caption(
                "All thresholds live exclusively in `rules/*.yaml`. GD rules default to `verified: false` "
                "until expert sign-off; rules lacking published thresholds in reference material stay `needs_expert_input`."
            )
            st.dataframe(
                [
                    {
                        "Rule ID": r.id,
                        "Family": r.family,
                        "Status": r.status,
                        "Base Severity": r.base_severity,
                        "Expert Verified": "Yes" if r.verified else "No",
                        "Source": r.source or "—",
                        "Clause": r.clause or "—",
                        "Description": r.description,
                    }
                    for r in rule_pack.rules.values()
                ],
                use_container_width=True,
                hide_index=True,
            )

        # ================================================================
        # TAB 4: BENCHMARK & ACCURACY REPORT
        # ================================================================
        with tab_bench:
            acc_path = pathlib.Path("docs/accuracy.md")
            if acc_path.is_file():
                st.markdown(acc_path.read_text(encoding="utf-8"))
            else:
                st.info("Run `make bench` to populate `docs/accuracy.md`.")


if __name__ == "__main__":
    main()
