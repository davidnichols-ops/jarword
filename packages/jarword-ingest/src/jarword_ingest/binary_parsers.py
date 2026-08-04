"""PDF and DOCX parsers — extract text and structure from binary documents.

Uses pypdf for PDF and python-docx for DOCX. Both are optional dependencies;
if not installed, the parser raises a clear error with install instructions.

Parsed documents become standard Jarword Documents with chunks:
- Headings → ChunkKind.heading
- Paragraphs → ChunkKind.paragraph
- Tables → ChunkKind.code_block (with language="table")
- References → ChunkKind.reference
"""

from __future__ import annotations

import logging
from pathlib import Path

from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

logger = logging.getLogger(__name__)


# ─── PDF Parser ──────────────────────────────────────────────────────────


def parse_pdf(path: str | Path, filename: str | None = None, project_id: str = "") -> Document:
    """Parse a PDF file into a Document with chunks.

    Uses pypdf for text extraction. Maintains character offsets for provenance.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError(
            "pypdf is required for PDF parsing. Install with: pip install pypdf"
        ) from None

    path = Path(path)
    reader = PdfReader(str(path))
    fname = filename or path.name

    # Extract text from all pages, building a single content string
    content_parts: list[str] = []
    chunks: list[Chunk] = []
    char_offset = 0

    for page_num, page in enumerate(reader.pages):
        page_text = page.extract_text() or ""
        if not page_text.strip():
            continue

        # Split into lines and identify headings (larger font heuristic)
        lines = page_text.split("\n")
        current_section = ""
        section_level = 1

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Heuristic: short lines that don't end with sentence punctuation
            # and have title-case first word are likely headings
            is_heading = (
                len(line) < 80
                and not line.endswith(".")
                and not line.endswith(",")
                and not line.endswith(";")
                and line[0].isupper()
                and len(line.split()) <= 10
            )

            chunk_kind = ChunkKind.heading if is_heading else ChunkKind.paragraph
            if is_heading:
                current_section = line
                section_level = 1

            chunk = Chunk(
                id=f"pdf_{page_num}_{char_offset}",
                document_id="",
                kind=chunk_kind,
                content=line,
                char_start=char_offset,
                char_end=char_offset + len(line),
                section=current_section or f"Page {page_num + 1}",
                section_level=section_level,
                metadata={"page": page_num + 1},
            )
            chunks.append(chunk)
            content_parts.append(line)
            char_offset += len(line) + 1  # +1 for newline

    content = "\n".join(content_parts)

    return Document(
        id=f"doc_{path.stem}",
        project_id=project_id,
        filename=fname,
        format=DocumentFormat.pdf,
        content=content,
        chunks=chunks,
        metadata={"source": "pdf", "pages": len(reader.pages)},
    )


# ─── DOCX Parser ─────────────────────────────────────────────────────────


def parse_docx(path: str | Path, filename: str | None = None, project_id: str = "") -> Document:
    """Parse a DOCX file into a Document with chunks.

    Uses python-docx for extraction. Identifies headings by paragraph style.
    """
    try:
        from docx import Document as DocxDocument
    except ImportError:
        raise ImportError(
            "python-docx is required for DOCX parsing. Install with: pip install python-docx"
        ) from None

    path = Path(path)
    doc = DocxDocument(str(path))
    fname = filename or path.name

    content_parts: list[str] = []
    chunks: list[Chunk] = []
    char_offset = 0
    current_section = ""
    section_level = 1

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue

        # Identify headings by style name
        style_name = para.style.name.lower() if para.style else ""
        is_heading = "heading" in style_name or "title" in style_name

        if is_heading:
            # Extract heading level from style name (e.g., "Heading 2" → level 2)
            level = 1
            for part in style_name.split():
                if part.isdigit():
                    level = int(part)
                    break
            section_level = level
            current_section = text
            chunk_kind = ChunkKind.heading
        else:
            chunk_kind = ChunkKind.paragraph

        chunk = Chunk(
            id=f"docx_{char_offset}",
            document_id="",
            kind=chunk_kind,
            content=text,
            char_start=char_offset,
            char_end=char_offset + len(text),
            section=current_section or "Document",
            section_level=section_level,
            metadata={"style": style_name} if style_name else {},
        )
        chunks.append(chunk)
        content_parts.append(text)
        char_offset += len(text) + 1

    # Also extract tables
    for table_idx, table in enumerate(doc.tables):
        table_text_parts: list[str] = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            table_text_parts.append(" | ".join(cells))

        table_text = "\n".join(table_text_parts)
        if table_text.strip():
            chunk = Chunk(
                id=f"docx_table_{table_idx}",
                document_id="",
                kind=ChunkKind.code_block,
                content=table_text,
                char_start=char_offset,
                char_end=char_offset + len(table_text),
                section=current_section or "Document",
                section_level=section_level,
                metadata={"language": "table", "table_index": table_idx},
            )
            chunks.append(chunk)
            content_parts.append(table_text)
            char_offset += len(table_text) + 1

    content = "\n".join(content_parts)

    return Document(
        id=f"doc_{path.stem}",
        project_id=project_id,
        filename=fname,
        format=DocumentFormat("docx"),
        content=content,
        chunks=chunks,
        metadata={"source": "docx", "paragraphs": len(doc.paragraphs)},
    )


# ─── Registry ────────────────────────────────────────────────────────────


def is_pdf_available() -> bool:
    """Check if pypdf is installed."""
    try:
        import pypdf  # noqa: F401
        return True
    except ImportError:
        return False


def is_docx_available() -> bool:
    """Check if python-docx is installed."""
    try:
        import docx  # noqa: F401
        return True
    except ImportError:
        return False
