"""Ingestion package for PDF and Excel DPR documents."""

from dprsentinel.ingest.pdf_ingest import (
    ingest_pdf,
    render_pdf_page_with_highlight,
    retrieve_pdf_region_text,
)
from dprsentinel.ingest.pipeline import classify_document_role, discover_source_files, ingest_directory
from dprsentinel.ingest.xlsx_ingest import ingest_xlsx

__all__ = [
    "classify_document_role",
    "discover_source_files",
    "ingest_directory",
    "ingest_pdf",
    "ingest_xlsx",
    "render_pdf_page_with_highlight",
    "retrieve_pdf_region_text",
]
