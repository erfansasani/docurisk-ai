"""Docling adapter for born-digital English PDFs. OCR is disabled."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypedDict

if TYPE_CHECKING:
    from docling_core.types.doc import DoclingDocument


class ParsedPage(TypedDict):
    page_number: int
    text: str
    markdown: str


class TextBlock(TypedDict):
    block_number: int
    kind: Literal["heading", "paragraph"]
    source_text: str


class StructuredPage(ParsedPage):
    blocks: list[TextBlock]


class StructuredPDF(TypedDict):
    schema_version: Literal[1]
    docling_version: str
    pages: list[StructuredPage]


_TEXT_BLOCK_KINDS: dict[str, Literal["heading", "paragraph"]] = {
    "title": "heading",
    "section_header": "heading",
    "text": "paragraph",
    "paragraph": "paragraph",
}


@contextmanager
def _converted_document(
    path: Path, *, max_pages: int, max_bytes: int
) -> Iterator[DoclingDocument]:
    # Keep Docling optional so the API and fast tests can import without the models.
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)},
    )
    result = converter.convert(path, max_num_pages=max_pages, max_file_size=max_bytes)
    try:
        yield result.document
    finally:
        # Docling retains PDF backend handles until explicitly released.
        result.input.release()


def _export_pages(document: DoclingDocument) -> list[ParsedPage]:
    pages: list[ParsedPage] = [
        {
            "page_number": number,
            "text": document.export_to_text(page_no=number),
            "markdown": document.export_to_markdown(page_no=number),
        }
        for number in sorted(document.pages)
    ]
    if not pages or not any(page["text"].strip() for page in pages):
        raise ValueError("No extractable text found; scanned PDFs are not supported")
    return pages


def parse_pdf(path: Path, *, max_pages: int, max_bytes: int) -> list[ParsedPage]:
    """Return the existing per-page plain text and Markdown result."""
    with _converted_document(path, max_pages=max_pages, max_bytes=max_bytes) as document:
        return _export_pages(document)


def _text_blocks_by_page(
    document: DoclingDocument, page_numbers: list[int]
) -> dict[int, list[TextBlock]]:
    from docling_core.types.doc import TextItem

    blocks_by_page: dict[int, list[TextBlock]] = {number: [] for number in page_numbers}
    for item, _level in document.iterate_items():
        if not isinstance(item, TextItem):
            continue
        kind = _TEXT_BLOCK_KINDS.get(item.label.value)
        if kind is None or not item.orig.strip():
            continue
        source_pages = {entry.page_no for entry in item.prov}
        if len(source_pages) != 1:
            # Missing or multi-page provenance cannot identify a single source page.
            continue
        page_number = next(iter(source_pages))
        if page_number not in blocks_by_page:
            continue
        blocks = blocks_by_page[page_number]
        blocks.append(
            {"block_number": len(blocks) + 1, "kind": kind, "source_text": item.orig}
        )
    return blocks_by_page


def parse_pdf_with_blocks(path: Path, *, max_pages: int, max_bytes: int) -> StructuredPDF:
    """Convert a local, trusted PDF to versioned heading and paragraph blocks."""
    with _converted_document(path, max_pages=max_pages, max_bytes=max_bytes) as document:
        pages = _export_pages(document)
        page_numbers = [page["page_number"] for page in pages]
        if page_numbers != list(range(1, len(pages) + 1)):
            raise ValueError("Unexpected Docling page numbering")
        blocks_by_page = _text_blocks_by_page(document, page_numbers)
        return {
            "schema_version": 1,
            "docling_version": version("docling"),
            "pages": [{**page, "blocks": blocks_by_page[page["page_number"]]} for page in pages],
        }
