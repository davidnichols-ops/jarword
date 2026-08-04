"""Tests for PDF and DOCX binary parsers.

Tests use mocking since pypdf and python-docx may not be installed.
The tests verify:
1. Correct error when library not installed
2. Correct Document structure when library is available (mocked)
3. Chunk creation with proper offsets
4. Heading detection
5. Table extraction (DOCX)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from jarword_ingest.binary_parsers import (
    is_docx_available,
    is_pdf_available,
    parse_docx,
    parse_pdf,
)
from jarword_ingest.models import ChunkKind, DocumentFormat


class TestAvailability:
    def test_is_pdf_available_returns_bool(self):
        assert isinstance(is_pdf_available(), bool)

    def test_is_docx_available_returns_bool(self):
        assert isinstance(is_docx_available(), bool)


class TestPDFParser:
    def test_parse_pdf_raises_without_pypdf(self, tmp_path):
        """Should raise ImportError with install instructions if pypdf not installed."""
        fake_path = tmp_path / "test.pdf"
        fake_path.write_text("fake pdf")

        with patch("builtins.__import__", side_effect=ImportError("no pypdf")):
            with pytest.raises(ImportError, match="pypdf"):
                parse_pdf(fake_path)

    def test_parse_pdf_creates_document(self, tmp_path):
        """Should create a Document with chunks from PDF text."""
        fake_path = tmp_path / "test.pdf"
        fake_path.write_text("fake")

        # Mock pypdf
        mock_page1 = MagicMock()
        mock_page1.extract_text.return_value = "Introduction\nThis is a paragraph.\nAnother line."
        mock_page2 = MagicMock()
        mock_page2.extract_text.return_value = "Conclusion\nFinal thoughts."

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page1, mock_page2]

        with patch.dict("sys.modules", {"pypdf": MagicMock(PdfReader=MagicMock(return_value=mock_reader))}):
            doc = parse_pdf(fake_path)

        assert doc.format == DocumentFormat.pdf
        assert len(doc.chunks) > 0
        assert "Introduction" in doc.content

    def test_parse_pdf_detects_headings(self, tmp_path):
        """Should detect title-case lines as headings."""
        fake_path = tmp_path / "test.pdf"
        fake_path.write_text("fake")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Introduction to Neural Networks\nThis is content about networks."

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page]

        with patch.dict("sys.modules", {"pypdf": MagicMock(PdfReader=MagicMock(return_value=mock_reader))}):
            doc = parse_pdf(fake_path)

        headings = [c for c in doc.chunks if c.kind == ChunkKind.heading]
        assert len(headings) >= 1
        assert "Introduction" in headings[0].content

    def test_parse_pdf_handles_empty_pages(self, tmp_path):
        """Should skip empty pages."""
        fake_path = tmp_path / "test.pdf"
        fake_path.write_text("fake")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = ""

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page]

        with patch.dict("sys.modules", {"pypdf": MagicMock(PdfReader=MagicMock(return_value=mock_reader))}):
            doc = parse_pdf(fake_path)

        assert len(doc.chunks) == 0

    def test_parse_pdf_preserves_offsets(self, tmp_path):
        """Chunks should have correct char_start and char_end."""
        fake_path = tmp_path / "test.pdf"
        fake_path.write_text("fake")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Hello\nWorld"

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page]

        with patch.dict("sys.modules", {"pypdf": MagicMock(PdfReader=MagicMock(return_value=mock_reader))}):
            doc = parse_pdf(fake_path)

        for chunk in doc.chunks:
            assert chunk.char_start >= 0
            assert chunk.char_end > chunk.char_start
            assert chunk.char_end <= len(doc.content) + len(doc.chunks)  # allow for newlines


class TestDOCXParser:
    def test_parse_docx_raises_without_docx(self, tmp_path):
        """Should raise ImportError with install instructions if python-docx not installed."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake docx")

        with patch("builtins.__import__", side_effect=ImportError("no docx")):
            with pytest.raises(ImportError, match="python-docx"):
                parse_docx(fake_path)

    def test_parse_docx_creates_document(self, tmp_path):
        """Should create a Document with chunks from DOCX paragraphs."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake")

        # Mock python-docx
        mock_para1 = MagicMock()
        mock_para1.text = "Introduction"
        mock_para1.style.name = "Heading 1"

        mock_para2 = MagicMock()
        mock_para2.text = "This is a paragraph of content."
        mock_para2.style.name = "Normal"

        mock_doc = MagicMock()
        mock_doc.paragraphs = [mock_para1, mock_para2]
        mock_doc.tables = []

        with patch.dict("sys.modules", {"docx": MagicMock(Document=MagicMock(return_value=mock_doc))}):
            doc = parse_docx(fake_path)

        assert doc.format.value == "docx"
        assert len(doc.chunks) == 2
        assert doc.chunks[0].kind == ChunkKind.heading
        assert doc.chunks[1].kind == ChunkKind.paragraph

    def test_parse_docx_detects_heading_level(self, tmp_path):
        """Should extract heading level from style name."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake")

        mock_para = MagicMock()
        mock_para.text = "Subsection"
        mock_para.style.name = "Heading 3"

        mock_doc = MagicMock()
        mock_doc.paragraphs = [mock_para]
        mock_doc.tables = []

        with patch.dict("sys.modules", {"docx": MagicMock(Document=MagicMock(return_value=mock_doc))}):
            doc = parse_docx(fake_path)

        assert doc.chunks[0].kind == ChunkKind.heading
        assert doc.chunks[0].section_level == 3

    def test_parse_docx_extracts_tables(self, tmp_path):
        """Should extract tables as code_block chunks."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake")

        mock_cell1 = MagicMock()
        mock_cell1.text = "Name"
        mock_cell2 = MagicMock()
        mock_cell2.text = "Value"
        mock_cell3 = MagicMock()
        mock_cell3.text = "Foo"
        mock_cell4 = MagicMock()
        mock_cell4.text = "42"

        mock_row1 = MagicMock()
        mock_row1.cells = [mock_cell1, mock_cell2]
        mock_row2 = MagicMock()
        mock_row2.cells = [mock_cell3, mock_cell4]

        mock_table = MagicMock()
        mock_table.rows = [mock_row1, mock_row2]

        mock_doc = MagicMock()
        mock_doc.paragraphs = []
        mock_doc.tables = [mock_table]

        with patch.dict("sys.modules", {"docx": MagicMock(Document=MagicMock(return_value=mock_doc))}):
            doc = parse_docx(fake_path)

        table_chunks = [c for c in doc.chunks if c.kind == ChunkKind.code_block]
        assert len(table_chunks) == 1
        assert "Name" in table_chunks[0].content
        assert "Foo" in table_chunks[0].content
        assert table_chunks[0].metadata.get("language") == "table"

    def test_parse_docx_skips_empty_paragraphs(self, tmp_path):
        """Should skip empty paragraphs."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake")

        mock_para1 = MagicMock()
        mock_para1.text = ""
        mock_para1.style.name = "Normal"

        mock_para2 = MagicMock()
        mock_para2.text = "Real content"
        mock_para2.style.name = "Normal"

        mock_doc = MagicMock()
        mock_doc.paragraphs = [mock_para1, mock_para2]
        mock_doc.tables = []

        with patch.dict("sys.modules", {"docx": MagicMock(Document=MagicMock(return_value=mock_doc))}):
            doc = parse_docx(fake_path)

        assert len(doc.chunks) == 1
        assert doc.chunks[0].content == "Real content"

    def test_parse_docx_preserves_offsets(self, tmp_path):
        """Chunks should have correct char_start and char_end."""
        fake_path = tmp_path / "test.docx"
        fake_path.write_text("fake")

        mock_para1 = MagicMock()
        mock_para1.text = "First"
        mock_para1.style.name = "Normal"

        mock_para2 = MagicMock()
        mock_para2.text = "Second"
        mock_para2.style.name = "Normal"

        mock_doc = MagicMock()
        mock_doc.paragraphs = [mock_para1, mock_para2]
        mock_doc.tables = []

        with patch.dict("sys.modules", {"docx": MagicMock(Document=MagicMock(return_value=mock_doc))}):
            doc = parse_docx(fake_path)

        assert doc.chunks[0].char_start == 0
        assert doc.chunks[1].char_start > doc.chunks[0].char_end
