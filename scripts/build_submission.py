"""Generate print-quality NHAI Hackathon submission PDFs and clean source archive.

Outputs under out/submission/ (gitignored):
  - 01_DPR_Sentinel_Concept_Note.pdf
  - 02_DPR_Sentinel_Technical_Documentation.pdf
  - 03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf
  - dpr-sentinel-source.zip (built via `git archive HEAD` — guaranteed free of ./data/)
  - sample_outputs/findings.xlsx & findings.json
"""

from __future__ import annotations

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


def _render_html_to_pdf(
    html_body: str,
    dest: pathlib.Path,
    *,
    doc_title: str,
    doc_subtitle: str,
) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    header_html = f"""
    <html>
    <head><meta charset="utf-8"><style>{_CSS}</style></head>
    <body>
      <div class="hero">
        <div class="hero-title">{html.escape(doc_title)}</div>
        <div class="hero-sub">{html.escape(doc_subtitle)}</div>
      </div>
      <div class="banner">
        DPR-Sentinel · NHAI Innovation Hackathon 8.0 · Deterministic-First · LLM_MODE=none (100% Offline) · Machine-generated outputs for officer review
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
    header_rect = mediabox + (42, 38, -42, -520)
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


def main() -> None:
    OUT_SUB.mkdir(parents=True, exist_ok=True)
    raw = DOC_SRC.read_text(encoding="utf-8")

    # Split Part A (Concept Note) and Part B (Technical Documentation)
    split_marker = "# PART B — TECHNICAL DOCUMENTATION"
    idx_b = raw.index(split_marker)
    idx_a = raw.index("# PART A — CONCEPT NOTE")
    part_a_md = raw[idx_a:idx_b].strip()
    part_b_md = raw[idx_b:].strip()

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
        doc_title="DPR-Sentinel — Concept Note & Technical Documentation",
        doc_subtitle="NHAI Innovation Hackathon 8.0 · Complete Written Submission",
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

    # Safety audit on the generated zip
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        files = [n for n in names if not n.endswith("/")]
        leaked = [n for n in files if "/data/" in n and not n.endswith(".gitkeep")]
        assert not leaked, f"Confidentiality guard failed! Found data files in zip: {leaked}"

    print(f"Generated 01_DPR_Sentinel_Concept_Note.pdf ({p_cn} pages)")
    print(f"Generated 02_DPR_Sentinel_Technical_Documentation.pdf ({p_td} pages)")
    print(f"Generated 03_DPR_Sentinel_Combined_Concept_and_TechDoc.pdf ({p_all} pages)")
    print(f"Generated dpr-sentinel-source.zip ({len(files)} tracked files, 0 confidential data files)")
    print(f"Copied sample outputs to {sample_out}")


if __name__ == "__main__":
    main()
