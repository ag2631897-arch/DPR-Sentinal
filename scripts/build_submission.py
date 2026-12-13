"""Generate print-quality NHAI Hackathon submission PDFs and clean source archive.

Outputs under out/submission/ (gitignored):
  - 01_DPR_Sentinel_Concept_Note.pdf
  - 02_DPR_Sentinel_Technical_Documentation.pdf
  - 03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf
  - dpr-sentinel-source.zip (built via `git archive HEAD` — guaranteed free of ./data/)
  - sample_outputs/findings.xlsx & findings.json
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import pathlib
import re
import shutil
import subprocess
import zipfile

import pymupdf

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC_SRC = REPO_ROOT / "docs" / "CONCEPT_NOTE_AND_TECHNICAL_DOCUMENTATION.md"
OUT_SUB = REPO_ROOT / "out" / "submission"
DEFAULT_LIVE_URL = "https://dpr-sentinel.up.railway.app"
DEFAULT_REPO_URL = "https://github.com/ag2631897-arch/DPR-Sentinal"

_ARCH_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 175" width="510" height="122">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0F294A"/>
    </marker>
    <marker id="arrd" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748B"/>
    </marker>
  </defs>
  <rect x="4" y="4" width="732" height="167" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1"/>
  <!-- Row 1 boxes -->
  <rect x="16" y="24" width="84" height="46" rx="6" fill="#0F294A"/>
  <text x="58" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">DPR Package</text>
  <text x="58" y="57" fill="#CBD5E1" font-size="8" text-anchor="middle" font-family="sans-serif">PDF · XLSX</text>

  <rect x="118" y="24" width="90" height="46" rx="6" fill="#1E40AF"/>
  <text x="163" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M1 Ingest</text>
  <text x="163" y="57" fill="#DBEAFE" font-size="7.5" text-anchor="middle" font-family="sans-serif">BBox · Cell Refs</text>

  <rect x="226" y="24" width="96" height="46" rx="6" fill="#1D4ED8"/>
  <text x="274" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M2–M3 Extract</text>
  <text x="274" y="57" fill="#DBEAFE" font-size="7.5" text-anchor="middle" font-family="sans-serif">Norm · Taxonomy</text>

  <rect x="340" y="24" width="94" height="46" rx="6" fill="#0F766E"/>
  <text x="387" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">Canonical DB</text>
  <text x="387" y="57" fill="#CCFBF1" font-size="7.5" text-anchor="middle" font-family="sans-serif">SQLite Store</text>

  <rect x="452" y="24" width="90" height="46" rx="6" fill="#B45309"/>
  <text x="497" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M4 Matcher</text>
  <text x="497" y="57" fill="#FEF3C7" font-size="7.5" text-anchor="middle" font-family="sans-serif">Hungarian 50m</text>

  <rect x="560" y="24" width="160" height="46" rx="6" fill="#991B1B"/>
  <text x="640" y="44" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M5 Rule Engine</text>
  <text x="640" y="57" fill="#FEE2E2" font-size="7.5" text-anchor="middle" font-family="sans-serif">CH · XD · BQ · CP · GD</text>

  <!-- Row 1 arrows -->
  <line x1="100" y1="47" x2="116" y2="47" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="208" y1="47" x2="224" y2="47" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="322" y1="47" x2="338" y2="47" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="434" y1="47" x2="450" y2="47" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="542" y1="47" x2="558" y2="47" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>

  <!-- Row 2 boxes -->
  <rect x="560" y="106" width="160" height="46" rx="6" fill="#0F294A"/>
  <text x="640" y="126" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M6 Observe &amp; Ground</text>
  <text x="640" y="139" fill="#CBD5E1" font-size="7.5" text-anchor="middle" font-family="sans-serif">Schema v1.0 · 0 Ungrounded</text>

  <rect x="370" y="106" width="162" height="46" rx="6" fill="#047857"/>
  <text x="451" y="126" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">M7 Officer Workbench</text>
  <text x="451" y="139" fill="#D1FAE5" font-size="7.5" text-anchor="middle" font-family="sans-serif">Side-by-Side PDF/Excel · Sign-Off</text>

  <rect x="200" y="106" width="142" height="46" rx="6" fill="#334155"/>
  <text x="271" y="126" fill="#FFFFFF" font-size="9.5" font-weight="bold" text-anchor="middle" font-family="sans-serif">Exports &amp; M8 Bench</text>
  <text x="271" y="139" fill="#E2E8F0" font-size="7.5" text-anchor="middle" font-family="sans-serif">XLSX · JSON · Fault Recall</text>

  <rect x="16" y="106" width="156" height="46" rx="6" fill="#FFFFFF" stroke="#64748B" stroke-width="1.2" stroke-dasharray="4,3"/>
  <text x="94" y="125" fill="#334155" font-size="9" font-weight="bold" text-anchor="middle" font-family="sans-serif">YAML Rule Pack &amp; LLM</text>
  <text x="94" y="139" fill="#64748B" font-size="7.5" text-anchor="middle" font-family="sans-serif">v0.1.0 · LLM_MODE=none</text>

  <!-- Row 2 arrows -->
  <line x1="640" y1="70" x2="640" y2="104" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="560" y1="129" x2="534" y2="129" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="370" y1="129" x2="344" y2="129" stroke="#0F294A" stroke-width="1.5" marker-end="url(#arr)"/>
  <line x1="172" y1="129" x2="198" y2="129" stroke="#64748B" stroke-width="1.1" stroke-dasharray="3,2" marker-end="url(#arrd)"/>
</svg>
"""

_CSS = """
body {
    font-family: sans-serif;
    font-size: 9.6pt;
    line-height: 1.46;
    color: #1E293B;
}
.hero {
    background-color: #0F294A;
    color: #FFFFFF;
    padding: 16px 20px;
    border-radius: 6px;
    margin-bottom: 12px;
}
.hero-title {
    font-size: 16pt;
    font-weight: bold;
    margin: 0 0 4px 0;
    color: #FFFFFF;
}
.hero-sub {
    font-size: 9.2pt;
    color: #CBD5E1;
    margin: 0;
}
.banner {
    background-color: #FFFBEB;
    border-left: 4px solid #D97706;
    color: #92400E;
    padding: 7px 12px;
    font-size: 8.6pt;
    font-weight: bold;
    margin-bottom: 14px;
}
.kpi-table {
    width: 100%;
    border-collapse: collapse;
    margin: 10px 0 14px 0;
}
.kpi-table td {
    border: 1px solid #CBD5E1;
    background-color: #F8FAFC;
    padding: 8px 10px;
    text-align: center;
    width: 25%;
}
.kpi-num {
    font-size: 13pt;
    font-weight: bold;
    color: #0F294A;
}
.kpi-lbl {
    font-size: 7.5pt;
    color: #475569;
    text-transform: uppercase;
}
h1 {
    font-size: 13.5pt;
    color: #0F294A;
    border-bottom: 2px solid #0F294A;
    padding-bottom: 4px;
    margin-top: 16px;
    margin-bottom: 8px;
}
h2 {
    font-size: 11pt;
    color: #163A63;
    margin-top: 13px;
    margin-bottom: 5px;
}
h3 {
    font-size: 9.8pt;
    color: #1E40AF;
    margin-top: 10px;
    margin-bottom: 4px;
}
p {
    margin: 0 0 7px 0;
    text-align: left;
}
ul, ol {
    margin: 4px 0 8px 0;
    padding-left: 18px;
}
li {
    margin-bottom: 3.5px;
}
table.data {
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 12px 0;
    font-size: 8.6pt;
}
table.data th {
    background-color: #0F294A;
    color: #FFFFFF;
    text-align: left;
    padding: 6px 8px;
    border: 1px solid #0F294A;
    font-weight: bold;
}
table.data td {
    padding: 5px 8px;
    border: 1px solid #CBD5E1;
    vertical-align: top;
}
table.data tr:nth-child(even) td {
    background-color: #F8FAFC;
}
code {
    font-family: monospace;
    font-size: 8.5pt;
    background-color: #F1F5F9;
    padding: 1px 3px;
    color: #0F294A;
}
.callout {
    background-color: #F0F9FF;
    border-left: 4px solid #0284C7;
    padding: 9px 12px;
    margin: 8px 0 12px 0;
    font-size: 9pt;
}
.svg-wrap {
    text-align: center;
    margin: 10px 0 12px 0;
}
.meta-box {
    border: 1px solid #CBD5E1;
    background-color: #F8FAFC;
    padding: 8px 12px;
    margin: 0 0 10px 0;
    font-size: 8.4pt;
    line-height: 1.5;
}
.meta-line {
    margin: 0 0 2px 0;
}
.meta-box a {
    color: #1D4ED8;
    text-decoration: underline;
}
.ui-shot-wrap {
    border: 1px solid #CBD5E1;
    padding: 8px;
    background-color: #F8FAFC;
    text-align: center;
    margin: 10px 0 10px 0;
}
.ui-caption {
    font-size: 8.5pt;
    color: #334155;
    line-height: 1.48;
    margin-top: 6px;
    text-align: left;
}
"""


def _inline_md(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"<b>\1</b>", s)
    return s


def _arch_img_tag() -> str:
    """Rasterize the architecture SVG at 300 DPI via PyMuPDF for razor-sharp PDF output."""
    svg_doc = pymupdf.open(stream=_ARCH_SVG.strip().encode("utf-8"), filetype="svg")
    pix = svg_doc[0].get_pixmap(dpi=300, alpha=False)
    png_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
    svg_doc.close()
    return f'<div class="svg-wrap"><img src="data:image/png;base64,{png_b64}" width="510"/></div>'


def _md_to_html(md_text: str, *, include_arch_svg: bool = False) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    in_ul = False
    in_ol = False

    def _close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        raw = lines[i].rstrip()
        stripped = raw.strip()

        if not stripped or stripped == "---":
            _close_lists()
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*:?-{2,}", lines[i + 1].strip()):
            _close_lists()
            hdr_cells = [c.strip() for c in stripped.strip("|").split("|")]
            out.append("<table class='data'><thead><tr>")
            for hc in hdr_cells:
                out.append(f"<th>{_inline_md(hc)}</th>")
            out.append("</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>")
                for rc in row_cells:
                    out.append(f"<td>{_inline_md(rc)}</td>")
                out.append("</tr>")
                i += 1
            out.append("</tbody></table>")
            continue

        # Headings
        if stripped.startswith("# "):
            _close_lists()
            out.append(f"<h1>{_inline_md(stripped[2:].strip())}</h1>")
            i += 1
            continue
        if stripped.startswith("## "):
            _close_lists()
            title = stripped[3:].strip()
            out.append(f"<h2>{_inline_md(title)}</h2>")
            if include_arch_svg and "Solution Architecture" in title:
                out.append(_arch_img_tag())
            i += 1
            continue
        if stripped.startswith("### "):
            _close_lists()
            out.append(f"<h3>{_inline_md(stripped[4:].strip())}</h3>")
            i += 1
            continue

        # Bullet list
        if stripped.startswith("- "):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_inline_md(stripped[2:].strip())}</li>")
            i += 1
            continue

        # Ordered list
        m_ol = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m_ol:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_inline_md(m_ol.group(2).strip())}</li>")
            i += 1
            continue

        _close_lists()
        out.append(f"<p>{_inline_md(stripped)}</p>")
        i += 1

    _close_lists()
    return "\n".join(out)


def _ui_screenshot_section(screenshot_path: pathlib.Path, live_url: str) -> str:
    """Build standalone HTML body for the Live Officer Review Workbench appendix page."""
    raw_bytes = screenshot_path.read_bytes()
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    mime = "image/jpeg" if screenshot_path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    return (
        "<h1>APPENDIX — LIVE OFFICER REVIEW WORKBENCH</h1>"
        "<p>A live deployed instance of DPR-Sentinel (running the full deterministic pipeline on a "
        "non-confidential synthetic highway DPR corridor so evaluators can test every workflow immediately "
        f"without local setup) is accessible at <a href='{html.escape(live_url)}'><b>{html.escape(live_url)}</b></a>. "
        "Officers can also upload any PDF/XLSX DPR package via the sidebar for immediate local-grade pre-scrutiny.</p>"
        f"<div class='ui-shot-wrap'><img src='data:{mime};base64,{b64}' width='495'/></div>"
        "<p class='ui-caption'><b>Figure 1 — Live Side-by-Side Source Evidence Inspector:</b> "
        "Left panel renders a zoomed provenance crop of Schedule B with the exact conflicting span cell "
        "(<code>2 x 35.00</code>) highlighted in red; right panel renders the matching Excel Cost Estimate slice "
        "(<code>Bridge!E5</code>, <code>2 x 20</code>) with soft-amber target row and red target-cell border. "
        "Officers record Accept, Save Note, Reject, or Reset decisions directly below and export Excel/JSON review reports.</p>"
        "<h2>Evaluator Quick-Check Walkthrough</h2>"
        "<ol>"
        f"<li>Open <a href='{html.escape(live_url)}'><b>{html.escape(live_url)}</b></a> — lands directly on the calm Review Queue with 4-stat summary strip and clickable findings table.</li>"
        "<li>Click any Critical row (e.g., <code>OBS-000005</code> Major Bridge span mismatch) to compare zoomed PDF highlights against live Excel slices side by side.</li>"
        "<li>Switch to <b>Analytics &amp; Accuracy</b> to inspect Severity/Rule-Family charts and measured benchmark recall, or click <b>Export</b> for Excel (.xlsx) and JSON (Schema v1.0) downloads.</li>"
        "<li>Open the left sidebar (<code>&gt;&gt;</code>) to upload any custom PDF/XLSX DPR package and watch the pipeline re-run live.</li>"
        "</ol>"
    )


def _render_html_to_pdf(
    html_body: str,
    dest: pathlib.Path,
    *,
    doc_title: str,
    doc_subtitle: str,
    meta_rows: list[tuple[str, str]] | None = None,
    appendix_html: str | None = None,
) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    meta_html = ""
    if meta_rows:
        lines_h = "".join(
            f"<p class='meta-line'><b>{html.escape(k)}:</b> {v}</p>" for k, v in meta_rows
        )
        meta_html = f"<div class='meta-box'>{lines_h}</div>"

    header_html = f"""
    <html>
    <head><meta charset="utf-8"><style>{_CSS}</style></head>
    <body>
      <div class="hero">
        <div class="hero-title">{html.escape(doc_title)}</div>
        <div class="hero-sub">{html.escape(doc_subtitle)}</div>
      </div>
      {meta_html}
      <div class="banner">
        DPR-Sentinel · NHAI Innovation Hackathon 8.0 · Deterministic-First · LLM_MODE=none (100% Offline) · Machine-generated — for review by the officer
      </div>
      <table class="kpi-table">
        <tr>
          <td><div class="kpi-num">100.0%</div><div class="kpi-lbl">Fault-Injection Recall (30/30)</div></td>
          <td><div class="kpi-num">3.0%</div><div class="kpi-lbl">Manual Audit FPR (2/66)</div></td>
          <td><div class="kpi-num">100.0%</div><div class="kpi-lbl">Gold Extraction Recall (38/38)</div></td>
          <td><div class="kpi-num">488.9 p/m</div><div class="kpi-lbl">Ingestion · 0.13s Validate</div></td>
        </tr>
      </table>
    </body>
    </html>
    """
    body_html = f"""
    <html>
    <head><meta charset="utf-8"><style>{_CSS}</style></head>
    <body>
      {html_body}
    </body>
    </html>
    """
    header_story = pymupdf.Story(html=header_html)
    body_story = pymupdf.Story(html=body_html)
    mediabox = pymupdf.paper_rect("a4")

    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)

    # Page 1: render dedicated header story first, then body below it (eliminates any page-2 CSS bleed)
    dev = writer.begin_page(mediabox)
    header_rect = mediabox + (42, 36, -42, -400)
    _, hdr_filled = header_story.place(header_rect)
    header_story.draw(dev)

    body_p1_rect = pymupdf.Rect(42, float(hdr_filled[3]) + 6.0, mediabox.width - 42, mediabox.height - 48)
    more, _ = body_story.place(body_p1_rect)
    body_story.draw(dev)
    writer.end_page()

    # Pages 2..N: clean top margin below subtle running header
    body_next_rect = mediabox + (42, 48, -42, -48)
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = body_story.place(body_next_rect)
        body_story.draw(dev)
        writer.end_page()

    # Dedicated clean Story for optional Appendix page (eliminates any table CSS bleed across page breaks)
    if appendix_html:
        app_story = pymupdf.Story(
            html=f"<html><head><meta charset='utf-8'><style>{_CSS}</style></head><body>{appendix_html}</body></html>"
        )
        more_app = 1
        while more_app:
            dev = writer.begin_page(mediabox)
            more_app, _ = app_story.place(body_next_rect)
            app_story.draw(dev)
            writer.end_page()

    writer.close()

    # Stamp crisp running header (pages 2+) and footer (all pages)
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    total = len(doc)
    for idx, page in enumerate(doc, start=1):
        if idx > 1:
            page.insert_text(
                (42, 27),
                doc_title,
                fontsize=7.5,
                color=(0.39, 0.45, 0.55),
            )
            page.insert_text(
                (page.rect.width - 178, 27),
                "NHAI Innovation Hackathon 8.0",
                fontsize=7.5,
                color=(0.39, 0.45, 0.55),
            )
            page.draw_line((42, 33), (page.rect.width - 42, 33), color=(0.85, 0.88, 0.92), width=0.5)
        y = page.rect.height - 26
        page.draw_line((42, y - 6), (page.rect.width - 42, y - 6), color=(0.8, 0.84, 0.88), width=0.6)
        page.insert_text(
            (42, y + 4),
            "DPR-Sentinel — NHAI Innovation Hackathon 8.0 (Confidential Submission)",
            fontsize=7.5,
            color=(0.39, 0.45, 0.55),
        )
        page.insert_text(
            (page.rect.width - 88, y + 4),
            f"Page {idx} of {total}",
            fontsize=7.5,
            color=(0.39, 0.45, 0.55),
        )
    doc.save(str(dest), deflate=True)
    doc.close()
    return total


def _build_submission_readme(live_url: str, repo_url: str) -> str:
    return f"""DPR-SENTINEL — NHAI INNOVATION HACKATHON 8.0 (HK0009) SUBMISSION PACKAGE
========================================================================

Project Title : DPR-Sentinel — Evidence-Linked Automated Pre-Scrutiny Assistant
                for National Highway Detailed Project Reports (DPRs)
Live Prototype: {live_url}
Source Repo   : {repo_url}
Execution Mode: 100% Offline Deterministic-First (LLM_MODE=none, Zero Telemetry)

HEADLINE MEASURED RESULTS
-------------------------
- Validation Recall (Seed 20261212, 6 fault categories): 30 / 30 (100.0%)
- Manual Audit False-Positive Rate (all 66 unmodified NH-753B findings): 2 / 66 (3.0% FPR)
- Extraction Recall (38 hand-verified NH-753B rows & 32 synthetic gold rows): 100.0%
- Grounding Verification (every finding number/chainage/code checked): 0 ungrounded warnings
- Throughput: 488.9 pages/min ingestion, 0.13 s validation on full 13-file / 734-page DPR

CONTENTS OF THIS PROPOSAL ARCHIVE
---------------------------------
1. 01_DPR_Sentinel_Complete_Proposal.pdf
   Complete NHAI Hackathon Proposal combining Cover Metadata, Live Links,
   Part A (Concept Note), Part B (Technical Documentation + 300-DPI Architecture),
   Measured Accuracy Tables, and Live Officer Review Workbench Visual Showcase.
2. 02_DPR_Sentinel_Concept_Note.pdf
   Standalone Concept Note (all 9 NHAI evaluation sections).
3. 03_DPR_Sentinel_Technical_Documentation.pdf
   Standalone Technical Documentation with Architecture Diagram and Worked Finding Trace.
4. 04_Sample_Review_Report_NH753B.xlsx
   Formatted Excel Officer Review Report produced on the sample NH-753B DPR
   (66 prioritized findings with exact page/cell provenance & Hard Rule 6 banner).
5. 05_Sample_Findings_Schema_v1.json
   Machine-readable Findings Schema v1.0 JSON export (0 grounding warnings).
6. 06_Metrics/
   benchmark_results.json and extraction_report.json (Hard Rule 7 transparency log).
7. 07_Source_Code/dpr_sentinel_source_code.zip
   Clean reproducible source archive built via `git archive HEAD` (0 confidential data files).

QUICK START FOR EVALUATORS
--------------------------
Option A — Instant Browser Demo (no setup):
  Open {live_url}
  (Runs the live pipeline on a non-confidential synthetic highway DPR corridor;
   open the left sidebar ">>" to upload any custom PDF/XLSX DPR files.)

Option B — Local / On-Premises Run (100% Offline):
  Unzip 07_Source_Code/dpr_sentinel_source_code.zip, place any DPR PDF/XLSX
  files into ./data/, and run:
    pip install -e ".[dev]"
    pytest -q
    python -m dprsentinel demo --data-dir data --out-dir out

DATA CONFIDENTIALITY GUARANTEE
------------------------------
Zero raw sample DPR PDFs or Excel files from NHAI's sample package are included
in this archive or pushed to GitHub / Railway. All analysis on sample DPR data
executed strictly offline locally with LLM_MODE=none and telemetry disabled.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build NHAI Hackathon submission PDFs and upload-ready proposal zip")
    parser.add_argument("--live-url", default=DEFAULT_LIVE_URL, help="Live deployed prototype URL")
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL, help="GitHub repository URL")
    parser.add_argument("--ui-screenshot", default=None, help="Optional non-confidential UI screenshot to embed")
    args = parser.parse_args()

    OUT_SUB.mkdir(parents=True, exist_ok=True)
    raw = DOC_SRC.read_text(encoding="utf-8")

    # Split Part A (Concept Note) and Part B (Technical Documentation)
    split_marker = "# PART B — TECHNICAL DOCUMENTATION"
    idx_b = raw.index(split_marker)
    idx_a = raw.index("# PART A — CONCEPT NOTE")
    part_a_md = raw[idx_a:idx_b].strip()
    part_b_md = raw[idx_b:].strip()

    live_link = f"<a href='{html.escape(args.live_url)}'>{html.escape(args.live_url)}</a>"
    repo_link = f"<a href='{html.escape(args.repo_url)}'>{html.escape(args.repo_url)}</a>"
    proposal_meta = [
        ("Challenge Track", "NHAI Innovation Hackathon 8.0 (HK0009) — Automated Review of National Highway DPRs"),
        ("Live Prototype", f"{live_link} (interactive synthetic corridor + live PDF/XLSX upload)"),
        ("Source Repository", f"{repo_link} (Python 3.11 · Docker · 116/116 automated tests)"),
        ("Governance & Privacy", "Deterministic-first · 100% offline default (LLM_MODE=none) · Zero telemetry"),
    ]

    ui_appendix = ""
    if args.ui_screenshot:
        shot_path = pathlib.Path(args.ui_screenshot)
        if shot_path.is_file():
            ui_appendix = _ui_screenshot_section(shot_path, args.live_url)

    p_cn = _render_html_to_pdf(
        _md_to_html(part_a_md, include_arch_svg=False),
        OUT_SUB / "01_DPR_Sentinel_Concept_Note.pdf",
        doc_title="DPR-Sentinel — Concept Note",
        doc_subtitle="Evidence-Linked Automated Pre-Scrutiny Assistant for National Highway DPRs",
    )
    p_td = _render_html_to_pdf(
        _md_to_html(part_b_md, include_arch_svg=True),
        OUT_SUB / "02_DPR_Sentinel_Technical_Documentation.pdf",
        doc_title="DPR-Sentinel — Technical Documentation",
        doc_subtitle="Architecture, Validation Logic, Worked Finding Trace, and Measured Accuracy Assessment",
    )
    p_all = _render_html_to_pdf(
        _md_to_html(part_a_md, include_arch_svg=False)
        + "<div style='page-break-before: always;'></div>"
        + _md_to_html(part_b_md, include_arch_svg=True),
        OUT_SUB / "03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf",
        doc_title="DPR-Sentinel — Official Hackathon Proposal",
        doc_subtitle="Concept Note, Technical Architecture, Measured Accuracy & Live Prototype Showcase",
        meta_rows=proposal_meta,
        appendix_html=ui_appendix or None,
    )

    # Copy sample outputs
    sample_out = OUT_SUB / "sample_outputs"
    sample_out.mkdir(parents=True, exist_ok=True)
    for fname in ("findings.xlsx", "findings.json", "extraction_report.json", "benchmark_results.json"):
        src = REPO_ROOT / "out" / fname
        if src.is_file():
            shutil.copy2(src, sample_out / fname)

    # Build clean source archive strictly from git HEAD (zero ./data/ or ./out/ files possible)
    zip_path = OUT_SUB / "dpr-sentinel-source.zip"
    subprocess.run(
        [
            "git",
            "-C",
            str(REPO_ROOT),
            "archive",
            "--format=zip",
            "--prefix=dpr-sentinel/",
            "HEAD",
            "-o",
            str(zip_path),
        ],
        check=True,
    )

    # Safety audit on the generated source zip
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        files = [n for n in names if not n.endswith("/")]
        leaked = [n for n in files if "/data/" in n and not n.endswith(".gitkeep")]
        assert not leaked, f"Confidentiality guard failed! Found data files in zip: {leaked}"

    # Build final NHAI portal upload ZIP (strictly alphanumeric + underscore filename, max 25 MB)
    proposal_zip = OUT_SUB / "DPRSentinel_NHAI_Hackathon_Proposal.zip"
    assert re.match(r"^[A-Za-z0-9_]+\.zip$", proposal_zip.name), "Portal filename rule violated!"
    with zipfile.ZipFile(proposal_zip, "w", compression=zipfile.ZIP_DEFLATED) as pz:
        pz.writestr("README_SUBMISSION.txt", _build_submission_readme(args.live_url, args.repo_url))
        pz.write(
            OUT_SUB / "03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf",
            "01_DPR_Sentinel_Complete_Proposal.pdf",
        )
        pz.write(
            OUT_SUB / "01_DPR_Sentinel_Concept_Note.pdf",
            "02_DPR_Sentinel_Concept_Note.pdf",
        )
        pz.write(
            OUT_SUB / "02_DPR_Sentinel_Technical_Documentation.pdf",
            "03_DPR_Sentinel_Technical_Documentation.pdf",
        )
        if (sample_out / "findings.xlsx").is_file():
            pz.write(sample_out / "findings.xlsx", "04_Sample_Review_Report_NH753B.xlsx")
        if (sample_out / "findings.json").is_file():
            pz.write(sample_out / "findings.json", "05_Sample_Findings_Schema_v1.json")
        if (sample_out / "benchmark_results.json").is_file():
            pz.write(sample_out / "benchmark_results.json", "06_Metrics/benchmark_results.json")
        if (sample_out / "extraction_report.json").is_file():
            pz.write(sample_out / "extraction_report.json", "06_Metrics/extraction_report.json")
        pz.write(zip_path, "07_Source_Code/dpr_sentinel_source_code.zip")

    size_mb = proposal_zip.stat().st_size / (1024 * 1024)
    assert size_mb < 25.0, f"Proposal zip exceeds 25 MB NHAI portal limit: {size_mb:.2f} MB"

    print(f"Generated 01_DPR_Sentinel_Concept_Note.pdf ({p_cn} pages)")
    print(f"Generated 02_DPR_Sentinel_Technical_Documentation.pdf ({p_td} pages)")
    print(f"Generated 03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf ({p_all} pages)")
    print(f"Generated dpr-sentinel-source.zip ({len(files)} tracked files, 0 confidential data files)")
    print(f"Generated {proposal_zip.name} ({size_mb:.2f} MB, NHAI portal compliant)")


if __name__ == "__main__":
    main()
