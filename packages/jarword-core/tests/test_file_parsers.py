"""Tests for jarword_core.file_parsers — PDF/DOCX/DOC/TXT/MD parsing.

The parsers return a uniform ``ParsedFile`` dict:
    {text, pages: [{page_num, text}], metadata: {title, author, pages}}

DOCX tests build a real .docx with python-docx (which can write) so the
full read path is exercised. PDF tests mock pdfplumber (no PDF writer is
available in the dependency set) plus a real blank-PDF round-trip via pypdf
to confirm the open path works. TXT/MD/DOC tests use real files on disk.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from jarword_core.file_parsers import (
    SUPPORTED_EXTENSIONS,
    FileParseError,
    parse_doc,
    parse_docx,
    parse_file,
    parse_md,
    parse_pdf,
    parse_txt,
)

# ─── Helpers ─────────────────────────────────────────────────────────────


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def _write_bytes(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path


def _make_real_docx(path: Path, paragraphs: list[tuple[str, str]], title: str = "", author: str = "") -> Path:
    """Build a real .docx using python-docx (which can write).

    ``paragraphs`` is a list of (text, style_name) tuples.
    """
    from docx import Document as DocxDocument

    doc = DocxDocument()
    if title:
        doc.core_properties.title = title
    if author:
        doc.core_properties.author = author
    for text, style in paragraphs:
        if style:
            doc.add_paragraph(text, style=style)
        else:
            doc.add_paragraph(text)
    doc.save(str(path))
    return path


# ─── parse_file dispatch ─────────────────────────────────────────────────


class TestParseFileDispatch:
    def test_supported_extensions_includes_all_required_formats(self):
        for ext in ("pdf", "docx", "doc", "txt", "md"):
            assert ext in SUPPORTED_EXTENSIONS

    def test_parse_file_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            parse_file(tmp_path / "nope.pdf")

    def test_parse_file_unsupported_extension_raises(self, tmp_path):
        p = _write(tmp_path / "thing.xyz", "hello")
        with pytest.raises(FileParseError, match="Unsupported"):
            parse_file(p)

    def test_parse_file_dispatches_txt(self, tmp_path):
        p = _write(tmp_path / "a.txt", "hello world")
        result = parse_file(p)
        assert result["text"] == "hello world"

    def test_parse_file_dispatches_md(self, tmp_path):
        p = _write(tmp_path / "a.md", "# Title\n\nbody")
        result = parse_file(p)
        assert "# Title" in result["text"]

    def test_parse_file_dispatches_markdown_long_ext(self, tmp_path):
        p = _write(tmp_path / "a.markdown", "# Hi")
        result = parse_file(p)
        assert result["text"] == "# Hi"

    def test_parse_file_dispatches_text_long_ext(self, tmp_path):
        p = _write(tmp_path / "a.text", "plain")
        result = parse_file(p)
        assert result["text"] == "plain"


# ─── TXT parser ──────────────────────────────────────────────────────────


class TestTxtParser:
    def test_returns_uniform_structure(self, tmp_path):
        p = _write(tmp_path / "doc.txt", "line one\nline two")
        result = parse_txt(p)
        assert isinstance(result, dict)
        assert set(result.keys()) == {"text", "pages", "metadata"}

    def test_text_is_full_content(self, tmp_path):
        p = _write(tmp_path / "doc.txt", "alpha\nbeta")
        assert parse_txt(p)["text"] == "alpha\nbeta"

    def test_single_page_with_page_num(self, tmp_path):
        p = _write(tmp_path / "doc.txt", "x")
        result = parse_txt(p)
        assert len(result["pages"]) == 1
        assert result["pages"][0]["page_num"] == 1
        assert result["pages"][0]["text"] == "x"

    def test_metadata_uses_filename_stem_as_title(self, tmp_path):
        p = _write(tmp_path / "My Notes.txt", "x")
        meta = parse_txt(p)["metadata"]
        assert meta["title"] == "My Notes"
        assert meta["author"] == ""
        assert meta["pages"] == 1

    def test_falls_back_to_latin1_for_non_utf8(self, tmp_path):
        # 0x92 is a smart quote in cp1252/latin-1, invalid as standalone utf-8.
        p = _write_bytes(tmp_path / "win.txt", b"caf\xe9")
        result = parse_txt(p)
        assert "caf" in result["text"]


# ─── Markdown parser ─────────────────────────────────────────────────────


class TestMdParser:
    def test_preserves_markdown_verbatim(self, tmp_path):
        md = "# Heading\n\nA paragraph with **bold**.\n\n- item 1\n- item 2\n"
        p = _write(tmp_path / "doc.md", md)
        assert parse_md(p)["text"] == md

    def test_single_page(self, tmp_path):
        p = _write(tmp_path / "doc.md", "# T\n\nbody")
        result = parse_md(p)
        assert len(result["pages"]) == 1
        assert result["pages"][0]["page_num"] == 1

    def test_metadata_title_is_stem(self, tmp_path):
        p = _write(tmp_path / "Report.md", "# R")
        assert parse_md(p)["metadata"]["title"] == "Report"


# ─── DOCX parser (real files) ────────────────────────────────────────────


class TestDocxParser:
    def test_parses_real_docx_text(self, tmp_path):
        p = _make_real_docx(
            tmp_path / "doc.docx",
            [("Introduction", "Heading 1"), ("Body paragraph here.", None)],
        )
        result = parse_docx(p)
        assert "Introduction" in result["text"]
        assert "Body paragraph here." in result["text"]

    def test_headings_get_markdown_prefix(self, tmp_path):
        p = _make_real_docx(
            tmp_path / "doc.docx",
            [("Top", "Heading 1"), ("Sub", "Heading 2"), ("Body", None)],
        )
        text = parse_docx(p)["text"]
        # Heading 1 → "# Top", Heading 2 → "## Sub"
        assert "# Top" in text
        assert "## Sub" in text

    def test_metadata_reads_core_properties(self, tmp_path):
        p = _make_real_docx(
            tmp_path / "doc.docx",
            [("Body", None)],
            title="My Doc Title",
            author="Jane Doe",
        )
        meta = parse_docx(p)["metadata"]
        assert meta["title"] == "My Doc Title"
        assert meta["author"] == "Jane Doe"
        assert meta["pages"] == 1

    def test_empty_paragraphs_are_skipped(self, tmp_path):
        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_paragraph("")
        doc.add_paragraph("real content")
        doc.save(str(tmp_path / "empty.docx"))
        result = parse_docx(tmp_path / "empty.docx")
        assert "real content" in result["text"]
        # The empty paragraph should not contribute a blank line block.
        assert result["text"].strip() == "real content"

    def test_tables_become_pipe_rows(self, tmp_path):
        from docx import Document as DocxDocument

        doc = DocxDocument()
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "Name"
        table.rows[0].cells[1].text = "Value"
        table.rows[1].cells[0].text = "Foo"
        table.rows[1].cells[1].text = "42"
        doc.save(str(tmp_path / "tab.docx"))
        text = parse_docx(tmp_path / "tab.docx")["text"]
        assert "Name | Value" in text
        assert "Foo | 42" in text

    def test_invalid_docx_raises_file_parse_error(self, tmp_path):
        p = _write_bytes(tmp_path / "bad.docx", b"not a real docx")
        with pytest.raises(FileParseError):
            parse_docx(p)

    def test_title_falls_back_to_stem_when_missing(self, tmp_path):
        p = _make_real_docx(tmp_path / "Notes.docx", [("Body", None)])
        assert parse_docx(p)["metadata"]["title"] == "Notes"


# ─── PDF parser (mocked + real blank round-trip) ─────────────────────────


class TestPdfParser:
    def _mock_pdf(self, pages_text: list[str], title: str = "", author: str = ""):
        """Build a fake pdfplumber.open context manager."""
        mock_pages = []
        for txt in pages_text:
            page = MagicMock()
            page.extract_text.return_value = txt
            mock_pages.append(page)

        mock_pdf = MagicMock()
        mock_pdf.pages = mock_pages
        mock_pdf.metadata = {}
        if title:
            mock_pdf.metadata["Title"] = title
        if author:
            mock_pdf.metadata["Author"] = author

        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_pdf)
        mock_cm.__exit__ = MagicMock(return_value=False)
        return mock_cm

    def test_returns_uniform_structure(self, tmp_path):
        p = _write_bytes(tmp_path / "x.pdf", b"fake")
        with patch("pdfplumber.open", return_value=self._mock_pdf(["hello"])):
            result = parse_pdf(p)
        assert set(result.keys()) == {"text", "pages", "metadata"}

    def test_extracts_text_per_page(self, tmp_path):
        p = _write_bytes(tmp_path / "x.pdf", b"fake")
        with patch("pdfplumber.open", return_value=self._mock_pdf(["page one", "page two"])):
            result = parse_pdf(p)
        assert result["text"] == "page one\n\npage two"
        assert len(result["pages"]) == 2
        assert result["pages"][0] == {"page_num": 1, "text": "page one"}
        assert result["pages"][1] == {"page_num": 2, "text": "page two"}

    def test_metadata_reads_pdf_info(self, tmp_path):
        p = _write_bytes(tmp_path / "x.pdf", b"fake")
        with patch("pdfplumber.open", return_value=self._mock_pdf(["x"], title="Paper", author="Alice")):
            meta = parse_pdf(p)["metadata"]
        assert meta["title"] == "Paper"
        assert meta["author"] == "Alice"
        assert meta["pages"] == 1

    def test_empty_pages_produce_empty_text(self, tmp_path):
        p = _write_bytes(tmp_path / "x.pdf", b"fake")
        with patch("pdfplumber.open", return_value=self._mock_pdf(["", ""])):
            result = parse_pdf(p)
        assert result["text"] == "\n\n"
        assert result["metadata"]["pages"] == 2

    def test_title_falls_back_to_stem(self, tmp_path):
        p = _write_bytes(tmp_path / "Report.pdf", b"fake")
        with patch("pdfplumber.open", return_value=self._mock_pdf(["x"])):
            assert parse_pdf(p)["metadata"]["title"] == "Report"

    def test_parse_error_on_open_failure(self, tmp_path):
        p = _write_bytes(tmp_path / "x.pdf", b"fake")

        class Boom(Exception):
            pass

        with patch("pdfplumber.open", side_effect=Boom("corrupt")):
            with pytest.raises(FileParseError, match="Failed to parse PDF"):
                parse_pdf(p)

    def test_real_blank_pdf_round_trip(self, tmp_path):
        """A real (blank) PDF created with pypdf should open without error."""
        from pypdf import PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        p = tmp_path / "blank.pdf"
        with open(p, "wb") as f:
            writer.write(f)

        result = parse_pdf(p)
        assert result["metadata"]["pages"] == 1
        # Blank page → empty (or whitespace) text.
        assert result["text"].strip() == ""


# ─── DOC (legacy) parser ─────────────────────────────────────────────────


class TestDocParser:
    def test_extracts_printable_text_from_binary(self, tmp_path):
        # A fake .doc with embedded printable text among binary noise.
        raw = b"\x00\x01DOS\x02 Hello World \x03\x00from a doc\x00\x00"
        p = _write_bytes(tmp_path / "legacy.doc", raw)
        result = parse_doc(p)
        assert "Hello World" in result["text"]
        assert "from a doc" in result["text"]

    def test_returns_single_page(self, tmp_path):
        p = _write_bytes(tmp_path / "legacy.doc", b"some text here")
        result = parse_doc(p)
        assert len(result["pages"]) == 1
        assert result["pages"][0]["page_num"] == 1

    def test_metadata_title_is_stem(self, tmp_path):
        p = _write_bytes(tmp_path / "Old.doc", b"text")
        assert parse_doc(p)["metadata"]["title"] == "Old"

    def test_empty_doc_produces_empty_text(self, tmp_path):
        p = _write_bytes(tmp_path / "empty.doc", b"\x00\x01\x02")
        result = parse_doc(p)
        assert result["text"].strip() == ""
