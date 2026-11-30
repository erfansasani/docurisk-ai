import sys
import types
from enum import Enum

import pytest

from docurisk import parser


class PDFDoc:
    pages = {2: object(), 1: object()}

    def export_to_text(self, *, page_no):
        return f"text-{page_no}"

    def export_to_markdown(self, *, page_no):
        return f"# page-{page_no}"


class Label(Enum):
    TITLE = "title"
    TEXT = "text"
    SECTION_HEADER = "section_header"
    PARAGRAPH = "paragraph"
    FOOTNOTE = "footnote"


class TextItem:
    def __init__(self, label, source_text, *page_numbers):
        self.label = label
        self.orig = source_text
        self.text = source_text.strip()
        self.prov = [types.SimpleNamespace(page_no=number) for number in page_numbers]


@pytest.fixture
def stub_docling(monkeypatch):
    def install(document):
        resource = types.SimpleNamespace(released=False)

        def release():
            resource.released = True

        resource.release = release

        class Converter:
            def __init__(self, **kwargs):
                pass

            def convert(self, path, **kwargs):
                assert kwargs["max_num_pages"] == 100
                assert kwargs["max_file_size"] == 2000
                return types.SimpleNamespace(document=document, input=resource)

        packages = {
            "docling": types.ModuleType("docling"),
            "docling.datamodel": types.ModuleType("docling.datamodel"),
            "docling.datamodel.base_models": types.SimpleNamespace(
                InputFormat=types.SimpleNamespace(PDF="pdf")
            ),
            "docling.datamodel.pipeline_options": types.SimpleNamespace(
                PdfPipelineOptions=lambda **kwargs: kwargs
            ),
            "docling.document_converter": types.SimpleNamespace(
                DocumentConverter=Converter,
                PdfFormatOption=lambda **kwargs: kwargs,
            ),
            "docling_core": types.ModuleType("docling_core"),
            "docling_core.types": types.ModuleType("docling_core.types"),
            "docling_core.types.doc": types.SimpleNamespace(TextItem=TextItem),
        }
        for key, value in packages.items():
            monkeypatch.setitem(sys.modules, key, value)
        return resource

    return install


def test_parser_calls_docling_and_preserves_page_numbers(stub_docling, tmp_path):
    resource = stub_docling(PDFDoc())
    result = parser.parse_pdf(tmp_path / "dummy.pdf", max_pages=100, max_bytes=2000)
    assert result == [
        {"page_number": 1, "text": "text-1", "markdown": "# page-1"},
        {"page_number": 2, "text": "text-2", "markdown": "# page-2"},
    ]
    assert resource.released


def test_structured_pdf_uses_docling_order_and_only_unambiguous_page_links(
    stub_docling, monkeypatch, tmp_path
):
    class StructuredDoc(PDFDoc):
        def iterate_items(self):
            yield TextItem(Label.TEXT, "Only on page two", 2), 1
            yield TextItem(Label.TITLE, "Agreement", 1, 1), 1
            yield TextItem(Label.TEXT, "  Original spacing  ", 1), 2
            yield TextItem(Label.TEXT, "Missing page"), 1
            yield TextItem(Label.PARAGRAPH, "Multiple pages", 1, 2), 1
            yield TextItem(Label.TEXT, "Unknown page", 3), 1
            yield TextItem(Label.FOOTNOTE, "Unsupported label", 1), 1
            yield TextItem(Label.TEXT, "  ", 1), 1
            yield TextItem(Label.SECTION_HEADER, "A later heading", 1), 1

    resource = stub_docling(StructuredDoc())
    extract = parser.parse_pdf_with_blocks
    monkeypatch.setattr(parser, "version", lambda _: "2.50.0")
    result = extract(tmp_path / "dummy.pdf", max_pages=100, max_bytes=2000)

    assert result["schema_version"] == 1
    assert result["docling_version"] == "2.50.0"
    assert [page["page_number"] for page in result["pages"]] == [1, 2]
    first, second = result["pages"]
    assert first["text"] == "text-1"
    assert first["markdown"] == "# page-1"
    assert first["blocks"] == [
        {"block_number": 1, "kind": "heading", "source_text": "Agreement"},
        {"block_number": 2, "kind": "paragraph", "source_text": "  Original spacing  "},
        {"block_number": 3, "kind": "heading", "source_text": "A later heading"},
    ]
    assert second["blocks"] == [
        {"block_number": 1, "kind": "paragraph", "source_text": "Only on page two"},
    ]
    assert resource.released
