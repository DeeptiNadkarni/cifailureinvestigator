import importlib.util
from pathlib import Path

import pytest
from pypdf import PdfReader

spec = importlib.util.spec_from_file_location("capstone_docs", Path(__file__).parents[1] / "scripts" / "render_capstone_docs.py")
documents = importlib.util.module_from_spec(spec)
spec.loader.exec_module(documents)


def test_renderer_rejects_extra_pages_without_replacing_existing_document(tmp_path):
    source = tmp_path / "source.md"
    source.write_text("# First\n" + "A source-grounded investigation. " * 10 +
                      "\n<!-- pagebreak -->\n# Second\n" + "Explicit limitations. " * 10)
    output = tmp_path / "document.pdf"
    output.write_bytes(b"previous verified output")
    with pytest.raises(ValueError, match="rendered 2"):
        documents.render(source, output, 1)
    assert output.read_bytes() == b"previous verified output"
    assert not output.with_suffix(".tmp.pdf").exists()


def test_renderer_preserves_literal_markup_and_meets_page_requirement(tmp_path):
    source = tmp_path / "source.md"
    source.write_text("# Diagnosis\nLiteral <tag> & expected/actual output. " +
                      "Check evidence, missing logs and uncertainty. " * 5)
    output = tmp_path / "document.pdf"
    documents.render(source, output, 1)
    pdf = PdfReader(output)
    assert len(pdf.pages) == 1
    assert "<tag> & expected/actual" in pdf.pages[0].extract_text()


def test_architecture_diagram_renders_vectors_not_raw_mermaid(tmp_path):
    source = tmp_path / "source.md"
    source.write_text('# System design\n## Architecture\n```mermaid\nflowchart TB\n'
                      '    UI["React dashboard"]\n    API["FastAPI and validation"]\n'
                      '    MODEL["Azure OpenAI"]\n    UI --> API\n    API --> MODEL\n```\n'
                      '### Rationale\nA bounded tool loop retrieves evidence, validates citations, '
                      'and reports uncertainty without executing repository code.')
    output = tmp_path / "diagram.pdf"
    documents.render(source, output, 1)
    page = PdfReader(output).pages[0]
    text = page.extract_text()
    assert "React dashboard" in text and "Azure OpenAI" in text
    assert "flowchart" not in text and "```" not in text and "###" not in text
    assert b" re" in page.get_contents().get_data() or b" m" in page.get_contents().get_data()


@pytest.mark.parametrize("diagram", [
    'flowchart TB\n A["API"]\n A --> Missing\n',
    'flowchart TB\n A["API"]\n B["Model"]\n A --> B\n B --> A\n',
    'flowchart LR\n A["API"]\n',
])
def test_invalid_diagrams_preserve_existing_pdf(tmp_path, diagram):
    source, output = tmp_path / "source.md", tmp_path / "diagram.pdf"
    source.write_text("# Architecture\n```mermaid\n" + diagram + "```\n")
    output.write_bytes(b"previous verified diagram")
    with pytest.raises(ValueError):
        documents.render(source, output, 1)
    assert output.read_bytes() == b"previous verified diagram"
