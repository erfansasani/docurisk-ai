# Local structured PDF output

The first increment of [DR-06](https://github.com/erfansasani/docurisk-ai/issues/6) adds a Python interface that returns headings and paragraphs for born-digital English PDFs. Run this example with a trusted local sample. The upload API continues to use its bounded worker and the existing page text and Markdown response.

~~~bash
python -m pip install -e '.[docling]'
~~~

~~~python
from pathlib import Path

from docurisk.parser import parse_pdf_with_blocks

document = parse_pdf_with_blocks(
    Path("synthetic-agreement.pdf"), max_pages=10, max_bytes=20 * 1024 * 1024
)
first_page_blocks = document["pages"][0]["blocks"]
~~~

The result contains an output `schema_version`, the installed `docling_version`, and pages in ascending one-based order. Each page keeps its existing plain text and Markdown. It also has a `blocks` list in the order reported by Docling, numbered from 1 on each page. Blocks contain `kind` (`heading` or `paragraph`) and Docling's original extracted `source_text`.

Structured blocks require a single known source page. Items without one clear page or with other labels are omitted from the block list. The current format covers text blocks. Structured tables and per-page failure reporting remain part of DR-06. Exact PDF coordinates and character offsets are tracked in [DR-07](https://github.com/erfansasani/docurisk-ai/issues/7).

The [integration test](../tests/test_docling_integration.py) generates its own two-page PDF and checks the existing worker response, page assignments, block types, and reading order with real Docling.
