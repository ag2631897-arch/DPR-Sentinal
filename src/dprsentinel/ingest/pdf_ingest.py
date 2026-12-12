"""PDF ingestion with exact page/bbox provenance, CAD guard, and OCR fallback hook (M1)."""

from __future__ import annotations

import hashlib
import io
import pathlib
from typing import Any

import pdfplumber
import pymupdf
from PIL import Image, ImageDraw

from dprsentinel.schemas import DocumentRecord, ExtractionIssue, ProvenanceElement


def _sha256_file(path: pathlib.Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _try_ocr_page(page: pymupdf.Page) -> tuple[str, float] | None:
    """Optional OCR fallback when pytesseract is installed and usable."""
    try:
        import pytesseract  # type: ignore[import-untyped]
    except Exception:
        return None
    try:
        pix = page.get_pixmap(dpi=200)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        words = []
        confs = []
        for txt, conf in zip(data.get("text", []), data.get("conf", []), strict=False):
            t = str(txt).strip()
            if t:
                words.append(t)
                try:
                    c = float(conf)
                    if c >= 0:
                        confs.append(c / 100.0)
                except ValueError:
                    pass
        if not words:
            return None
        avg_conf = sum(confs) / len(confs) if confs else 0.5
        return " ".join(words), round(avg_conf, 3)
    except Exception:
        return None


def _is_cad_or_large_pdf(
    path: pathlib.Path,
    doc: pymupdf.Document,
    ing_cfg: dict[str, Any],
) -> tuple[bool, str]:
    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > float(ing_cfg.get("large_pdf_mb_threshold", 50.0)):
        return True, f"file_size_mb={size_mb:.1f}"
    if len(doc) == 0:
        return False, ""
    p0 = doc[0]
    rect = p0.rect
    max_dim = max(rect.width, rect.height)
    if max_dim > float(ing_cfg.get("cad_max_page_dim_pt", 1200.0)):
        return True, f"large_sheet_dim_pt={max_dim:.0f}"
    drawings = len(p0.get_drawings())
    if drawings > int(ing_cfg.get("cad_max_drawings_per_page", 3000)):
        return True, f"cad_vector_paths_p1={drawings}"
    return False, ""


def ingest_pdf(
    path: pathlib.Path,
    *,
    doc_id: str,
    rel_path: str,
    role: str,
    profile: dict[str, Any],
    extract_tables: bool = True,
) -> tuple[DocumentRecord, list[ProvenanceElement], list[ExtractionIssue]]:
    """Ingest a PDF file into provenance-linked text blocks and table cells."""
    ing_cfg = profile.get("ingestion", {})
    min_chars = int(ing_cfg.get("min_digital_chars_per_page", 40))
    drawing_sample_pages = int(ing_cfg.get("drawing_sample_pages", 10))

    doc_name = path.name
    size_bytes = path.stat().st_size
    file_hash = _sha256_file(path)

    elements: list[ProvenanceElement] = []
    issues: list[ExtractionIssue] = []

    pymupdf_doc = pymupdf.open(path)
    n_pages = len(pymupdf_doc)
    is_cad, cad_reason = _is_cad_or_large_pdf(path, pymupdf_doc, ing_cfg)

    if is_cad and size_bytes > 50 * 1024 * 1024:
        # Thin prototype sampling for huge (>50MB) CAD drawing packages
        step = max(1, n_pages // max(1, drawing_sample_pages))
        page_indices = sorted(
            set(list(range(min(3, n_pages))) + list(range(0, n_pages, step))[:drawing_sample_pages])
        )
        issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                doc_name=doc_name,
                page="all",
                locator="document",
                issue_type="cad_drawing_thin_text_only",
                message=(
                    f"Large CAD drawing PDF ({cad_reason}); extracted text layer on "
                    f"{len(page_indices)}/{n_pages} sampled pages without grid table parsing."
                ),
                severity="Advisory",
                details={"sampled_pages": [i + 1 for i in page_indices], "total_pages": n_pages},
            )
        )
    else:
        page_indices = list(range(n_pages))
        if is_cad:
            issues.append(
                ExtractionIssue(
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page="all",
                    locator="document",
                    issue_type="cad_drawing_thin_text_only",
                    message=(
                        f"CAD drawing sheet detected ({cad_reason}); extracted text layer across "
                        f"all {n_pages} pages without grid table parsing."
                    ),
                    severity="Advisory",
                    details={"reason": cad_reason},
                )
            )

    digital_pages = 0
    scanned_pages = 0
    page_offsets: dict[int, tuple[float, float]] = {}
    table_eligible_indices: list[int] = []
    max_table_drawings = int(ing_cfg.get("table_max_drawings_per_page", 1200))
    skipped_vector_table_pages: list[int] = []

    for idx in page_indices:
        page_num = idx + 1
        page = pymupdf_doc[idx]
        page_offsets[page_num] = (float(page.rect.x0), float(page.rect.y0))
        blocks = page.get_text("blocks") or []
        text_blocks = [b for b in blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
        total_chars = sum(len(str(b[4]).strip()) for b in text_blocks)

        if total_chars >= min_chars:
            digital_pages += 1
            if not is_cad and extract_tables:
                n_draw = len(page.get_drawings())
                if n_draw <= max_table_drawings:
                    table_eligible_indices.append(idx)
                else:
                    skipped_vector_table_pages.append(page_num)
            for b_idx, b in enumerate(text_blocks):
                x0, y0, x1, y1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
                txt = str(b[4]).strip()
                elements.append(
                    ProvenanceElement(
                        element_id=f"{doc_id}:p{page_num}:b{b_idx}",
                        doc_id=doc_id,
                        doc_name=doc_name,
                        element_type="text_block",
                        page=page_num,
                        locator=f"Page {page_num}, Block {b_idx + 1}",
                        bbox=[round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                        raw_text=txt,
                        method="pymupdf_text",
                        confidence=1.0,
                        metadata={"page_w": round(page.rect.width, 2), "page_h": round(page.rect.height, 2)},
                    )
                )
        else:
            scanned_pages += 1
            ocr_res = _try_ocr_page(page)
            if ocr_res is not None:
                ocr_text, ocr_conf = ocr_res
                elements.append(
                    ProvenanceElement(
                        element_id=f"{doc_id}:p{page_num}:ocr0",
                        doc_id=doc_id,
                        doc_name=doc_name,
                        element_type="text_block",
                        page=page_num,
                        locator=f"Page {page_num}, OCR full-page",
                        bbox=[
                            round(page.rect.x0, 2),
                            round(page.rect.y0, 2),
                            round(page.rect.x1, 2),
                            round(page.rect.y1, 2),
                        ],
                        raw_text=ocr_text,
                        method="ocr_fallback",
                        confidence=ocr_conf,
                    )
                )
            else:
                elements.append(
                    ProvenanceElement(
                        element_id=f"{doc_id}:p{page_num}:img0",
                        doc_id=doc_id,
                        doc_name=doc_name,
                        element_type="image_only_page",
                        page=page_num,
                        locator=f"Page {page_num}, Image/Graphic page",
                        bbox=[
                            round(page.rect.x0, 2),
                            round(page.rect.y0, 2),
                            round(page.rect.x1, 2),
                            round(page.rect.y1, 2),
                        ],
                        raw_text="",
                        method="image_only_unocred",
                        confidence=0.0,
                        metadata={"char_count": total_chars},
                    )
                )
                issues.append(
                    ExtractionIssue(
                        doc_id=doc_id,
                        doc_name=doc_name,
                        page=page_num,
                        locator=f"Page {page_num}",
                        issue_type="low_text_or_scanned_page",
                        message=(
                            f"Page {page_num} has only {total_chars} digital text characters "
                            f"(< {min_chars}) and no OCR backend produced text."
                        ),
                        severity="Advisory",
                        details={"char_count": total_chars},
                    )
                )

    pymupdf_doc.close()

    if skipped_vector_table_pages:
        issues.append(
            ExtractionIssue(
                doc_id=doc_id,
                doc_name=doc_name,
                page=",".join(str(p) for p in skipped_vector_table_pages[:20]),
                locator="vector_guard",
                issue_type="high_vector_density_table_skipped",
                message=(
                    f"Skipped grid table parsing on {len(skipped_vector_table_pages)} high-vector-density "
                    f"chart/drawing page(s); retained PyMuPDF text blocks."
                ),
                severity="Advisory",
                details={"pages": skipped_vector_table_pages},
            )
        )

    # Table extraction with cell-level bboxes via pdfplumber (non-CAD PDFs)
    if extract_tables and not is_cad and table_eligible_indices:
        try:
            pdf = pdfplumber.open(path)
            try:
                for idx in table_eligible_indices:
                    if idx >= len(pdf.pages):
                        continue
                    page_num = idx + 1
                    pl_page = pdf.pages[idx]
                    ox, oy = page_offsets.get(page_num, (0.0, 0.0))
                    pl_ox = float(pl_page.bbox[0]) if pl_page.bbox else 0.0
                    pl_oy = float(pl_page.bbox[1]) if pl_page.bbox else 0.0
                    dx = ox - pl_ox
                    dy = oy - pl_oy

                    found_tables = pl_page.find_tables() or []
                    for t_idx, tbl in enumerate(found_tables):
                        extracted = tbl.extract() or []
                        rows_meta = tbl.rows or []
                        for r_idx, row_vals in enumerate(extracted):
                            row_cells = rows_meta[r_idx].cells if r_idx < len(rows_meta) else []
                            for c_idx, cell_val in enumerate(row_vals):
                                txt = (cell_val or "").strip()
                                cell_bbox = (
                                    row_cells[c_idx]
                                    if c_idx < len(row_cells) and row_cells[c_idx] is not None
                                    else tbl.bbox
                                )
                                bbox_list = [
                                    round(float(cell_bbox[0]) + dx, 2),
                                    round(float(cell_bbox[1]) + dy, 2),
                                    round(float(cell_bbox[2]) + dx, 2),
                                    round(float(cell_bbox[3]) + dy, 2),
                                ]
                                elements.append(
                                    ProvenanceElement(
                                        element_id=f"{doc_id}:p{page_num}:t{t_idx}:r{r_idx}:c{c_idx}",
                                        doc_id=doc_id,
                                        doc_name=doc_name,
                                        element_type="table_cell",
                                        page=page_num,
                                        table_idx=t_idx,
                                        row_idx=r_idx,
                                        col_idx=c_idx,
                                        locator=f"Page {page_num}, Table {t_idx + 1}, row {r_idx + 1}, col {c_idx + 1}",
                                        bbox=bbox_list,
                                        raw_text=txt,
                                        method="pdfplumber_table",
                                        confidence=0.96,
                                    )
                                )
            finally:
                try:
                    pdf.close()
                except Exception:
                    pass
        except Exception as exc:
            issues.append(
                ExtractionIssue(
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page="all",
                    locator="pdfplumber",
                    issue_type="pdfplumber_parse_error",
                    message=f"pdfplumber table extraction failed ({type(exc).__name__}: {exc}); retained PyMuPDF text blocks.",
                    severity="Advisory",
                )
            )

    record = DocumentRecord(
        doc_id=doc_id,
        doc_name=doc_name,
        rel_path=rel_path,
        abs_path=str(path.resolve()),
        ext=".pdf",
        role=role,
        size_bytes=size_bytes,
        page_count=n_pages,
        digital_pages=digital_pages,
        scanned_pages=scanned_pages,
        is_cad_drawing=is_cad,
        sha256=file_hash,
    )
    return record, elements, issues


def retrieve_pdf_region_text(
    pdf_path: pathlib.Path | str,
    page_num: int,
    bbox: list[float],
    *,
    pad: float = 2.0,
) -> str:
    """Retrieve text directly from a PDF page region defined by [x0, y0, x1, y1] provenance."""
    doc = pymupdf.open(pdf_path)
    try:
        if page_num < 1 or page_num > len(doc):
            raise IndexError(f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        rect = pymupdf.Rect(
            max(page.rect.x0, bbox[0] - pad),
            max(page.rect.y0, bbox[1] - pad),
            min(page.rect.x1, bbox[2] + pad),
            min(page.rect.y1, bbox[3] + pad),
        )
        return page.get_text("text", clip=rect).strip()
    finally:
        doc.close()


def render_pdf_page_with_highlight(
    pdf_path: pathlib.Path | str,
    page_num: int,
    bbox: list[float] | None = None,
    *,
    dpi: int = 150,
    highlight_color: tuple[int, int, int] = (220, 38, 38),
) -> bytes:
    """Render a PDF page as PNG bytes with an optional provenance bbox highlight."""
    doc = pymupdf.open(pdf_path)
    try:
        if page_num < 1 or page_num > len(doc):
            raise IndexError(f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        scale = dpi / 72.0
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGBA")

        if bbox is not None and len(bbox) == 4:
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            ox, oy = float(page.rect.x0), float(page.rect.y0)
            x0 = (bbox[0] - ox) * scale
            y0 = (bbox[1] - oy) * scale
            x1 = (bbox[2] - ox) * scale
            y1 = (bbox[3] - oy) * scale
            pad = 3.0
            box = [max(0.0, x0 - pad), max(0.0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)]
            draw.rectangle(box, fill=(*highlight_color, 55), outline=(*highlight_color, 255), width=3)
            img = Image.alpha_composite(img, overlay)

        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG")
        return out.getvalue()
    finally:
        doc.close()


def render_pdf_bbox_crop(
    pdf_path: pathlib.Path | str,
    page_num: int,
    bbox: list[float],
    *,
    dpi: int = 210,
    pad_x: float = 260.0,
    pad_y: float = 115.0,
    highlight_color: tuple[int, int, int] = (220, 38, 38),
) -> bytes:
    """Render a high-resolution zoomed crop around a provenance bbox with red highlight."""
    doc = pymupdf.open(pdf_path)
    try:
        if page_num < 1 or page_num > len(doc):
            raise IndexError(f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        scale = dpi / 72.0
        clip = pymupdf.Rect(
            max(page.rect.x0, bbox[0] - pad_x),
            max(page.rect.y0, bbox[1] - pad_y),
            min(page.rect.x1, bbox[2] + pad_x),
            min(page.rect.y1, bbox[3] + pad_y),
        )
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGBA")

        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        x0 = (bbox[0] - clip.x0) * scale
        y0 = (bbox[1] - clip.y0) * scale
        x1 = (bbox[2] - clip.x0) * scale
        y1 = (bbox[3] - clip.y0) * scale
        pad = 4.0
        box = [max(0.0, x0 - pad), max(0.0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)]
        draw.rectangle(box, fill=(*highlight_color, 55), outline=(*highlight_color, 255), width=3)
        img = Image.alpha_composite(img, overlay)

        out = io.BytesIO()
        img.convert("RGB").save(out, format="PNG")
        return out.getvalue()
    finally:
        doc.close()
