"""Run the bounded worker and structured adapter with real Docling."""

from importlib.metadata import version

import pytest
from reportlab.pdfgen.canvas import Canvas

from docurisk import parser
from docurisk.isolated import run_isolated_pdf

pytestmark = pytest.mark.docling_integration


def test_real_pdf_conversion_with_docling(tmp_path):
    pdf_file = tmp_path / "sample.pdf"
    canvas = Canvas(str(pdf_file))
    fixture = [
        ("Service Agreement", "Effective date is January 15, 2025."),
        ("Confidentiality", "The parties will protect confidential information."),
    ]
    for heading, opening in fixture:
        canvas.setFont("Helvetica-Bold", 26)
        canvas.drawString(72, 685, heading)
        canvas.setFont("Helvetica", 12)
        canvas.drawString(72, 630, opening)
        canvas.drawString(72, 614, "The terms of this agreement apply to both parties.")
        canvas.showPage()
    canvas.save()

    # Keep the worker as the first conversion so CI still checks the cold-start path.
    limits = {"max_pages": 10, "max_bytes": 20 * 1024 * 1024}
    count, pages = run_isolated_pdf(pdf_file, **limits)
    structured = parser.parse_pdf_with_blocks(pdf_file, **limits)

    assert count == 2
    assert [page["page_number"] for page in pages] == [1, 2]
    assert [page["page_number"] for page in structured["pages"]] == [1, 2]
    assert structured["schema_version"] == 1
    assert structured["docling_version"] == version("docling")
    for page, (heading, opening) in zip(pages, fixture, strict=True):
        assert heading in page["text"]
        assert opening in page["markdown"]
    for page, (heading, opening) in zip(structured["pages"], fixture, strict=True):
        blocks = page["blocks"]
        heading_position = next(
            (
                i for i, block in enumerate(blocks)
                if block["kind"] == "heading" and heading in block["source_text"]
            ),
            None,
        )
        paragraph_position = next(
            (
                i for i, block in enumerate(blocks)
                if block["kind"] == "paragraph" and opening in block["source_text"]
            ),
            None,
        )
        assert heading_position is not None, f"Missing heading on page {page['page_number']}"
        assert paragraph_position is not None, f"Missing paragraph on page {page['page_number']}"
        assert heading_position < paragraph_position
        assert [block["block_number"] for block in blocks] == list(range(1, len(blocks) + 1))
