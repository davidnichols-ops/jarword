"""File parsers — extract text, pages, and metadata from common document formats.

This is a lightweight, dependency-typed parsing layer that returns a uniform
``ParsedFile`` dict for every supported format:

    {
        "text": str,                       # full extracted text
        "pages": [{"page_num": int, "text": str}, ...],
        "metadata": {"title": str, "author": str, "pages": int},
    }

Supported formats:
- PDF  → pdfplumber (page-aware extraction)
- DOCX → python-docx (paragraph + heading extraction)
- DOC  → legacy binary Word; falls back to a best-effort text scan
- TXT  → plain text (single "page")
- MD   → markdown (single "page", raw text preserved)

The parsers are intentionally simple and deterministic. They do NOT produce
span-tracked chunks — that is the job of the ingestion pipeline
(``jarword_ingest.parsers``). This module is the "get text out of a binary
file" step that feeds into the pipeline.

Both ``pdfplumber`` and ``python-docx`` are declared dependencies of
``jarword-core``, so they are always available when the package is installed.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict


class PageInfo(TypedDict):
    """A single extracted page (or logical page-equivalent)."""

    page_num: int
    text: str


class FileMetadata(TypedDict):
    """Metadata extracted from a file."""

    title: str
    author: str
    pages: int


class ParsedFile(TypedDict):
    """The uniform result returned by every parser."""

    text: str
    pages: list[PageInfo]
    metadata: FileMetadata


class FileParseError(Exception):
    """Raised when a file cannot be parsed."""


# Supported file extensions (lowercase, without the leading dot).
SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {"pdf", "docx", "doc", "txt", "text", "md", "markdown"}
)


def parse_file(path: str | Path) -> ParsedFile:
    """Parse a file into a :class:`ParsedFile` based on its extension.

    Raises:
        FileNotFoundError: if the file does not exist.
        FileParseError: if the extension is unsupported or parsing fails.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    suffix = path.suffix.lower().lstrip(".")
    if suffix not in SUPPORTED_EXTENSIONS:
        raise FileParseError(
            f"Unsupported file extension: .{suffix}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    if suffix == "pdf":
        return parse_pdf(path)
    if suffix == "docx":
        return parse_docx(path)
    if suffix == "doc":
        return parse_doc(path)
    if suffix in ("txt", "text"):
        return parse_txt(path)
    # markdown
    return parse_md(path)


# ─── PDF ─────────────────────────────────────────────────────────────────


def parse_pdf(path: str | Path) -> ParsedFile:
    """Parse a PDF using pdfplumber.

    Extracts text per page, preserving page boundaries. Metadata (title,
    author) is read from the PDF info dictionary when available.
    """
    try:
        import pdfplumber
    except ImportError as e:  # pragma: no cover - dep is declared
        raise FileParseError(
            "pdfplumber is required for PDF parsing. "
            "Install with: pip install pdfplumber"
        ) from e

    path = Path(path)
    pages: list[PageInfo] = []
    text_parts: list[str] = []
    title = ""
    author = ""

    try:
        with pdfplumber.open(str(path)) as pdf:
            for i, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                pages.append({"page_num": i + 1, "text": page_text})
                text_parts.append(page_text)

            # Metadata lives on the underlying pdfminer document.
            info = getattr(pdf, "metadata", None) or {}
            if isinstance(info, dict):
                title = str(info.get("Title") or "")
                author = str(info.get("Author") or "")
    except FileParseError:
        raise
    except Exception as e:
        raise FileParseError(f"Failed to parse PDF {path.name}: {e}") from e

    full_text = "\n\n".join(text_parts)
    return {
        "text": full_text,
        "pages": pages,
        "metadata": {
            "title": title or path.stem,
            "author": author,
            "pages": len(pages),
        },
    }


# ─── DOCX ────────────────────────────────────────────────────────────────


def parse_docx(path: str | Path) -> ParsedFile:
    """Parse a DOCX using python-docx.

    Headings and paragraphs are joined into a single text stream. Core
    properties (title, author) are read when available. DOCX has no native
    page concept, so the whole document is reported as a single page.
    """
    try:
        from docx import Document as DocxDocument
    except ImportError as e:  # pragma: no cover - dep is declared
        raise FileParseError(
            "python-docx is required for DOCX parsing. "
            "Install with: pip install python-docx"
        ) from e

    path = Path(path)
    try:
        doc = DocxDocument(str(path))
    except Exception as e:
        raise FileParseError(f"Failed to open DOCX {path.name}: {e}") from e

    text_parts: list[str] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if "heading" in style_name.lower() or "title" in style_name.lower():
            # Promote headings with a markdown-style prefix so downstream
            # markdown parsing can detect structure.
            level = _docx_heading_level(style_name)
            text_parts.append(f"{'#' * level} {text}")
        else:
            text_parts.append(text)

    # Tables → pipe-delimited rows so the text is preserved.
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            text_parts.append(" | ".join(cells))

    full_text = "\n\n".join(text_parts)

    title = ""
    author = ""
    core_props = getattr(doc, "core_properties", None)
    if core_props is not None:
        title = str(getattr(core_props, "title", "") or "")
        author = str(getattr(core_props, "author", "") or "")

    return {
        "text": full_text,
        "pages": [{"page_num": 1, "text": full_text}],
        "metadata": {
            "title": title or path.stem,
            "author": author,
            "pages": 1,
        },
    }


def _docx_heading_level(style_name: str) -> int:
    """Extract the heading level from a DOCX style name (e.g. 'Heading 2' → 2)."""
    for part in style_name.split():
        if part.isdigit():
            return max(1, int(part))
    return 1


# ─── DOC (legacy) ────────────────────────────────────────────────────────


def parse_doc(path: str | Path) -> ParsedFile:
    """Parse a legacy ``.doc`` file.

    python-docx does not support the binary ``.doc`` format. We perform a
    best-effort extraction of printable text from the binary stream. This is
    lossy but lets users at least import the content. For full fidelity the
    user should convert to ``.docx`` first.
    """
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise FileParseError(f"Failed to read DOC {path.name}: {e}") from e

    text = _extract_text_from_binary_doc(raw)
    if not text.strip():
        # Fall back to a latin-1 decode of the whole stream and keep
        # printable runs — better than nothing.
        try:
            text = _printable_runs(raw.decode("latin-1", errors="ignore"))
        except Exception:
            text = ""

    return {
        "text": text,
        "pages": [{"page_num": 1, "text": text}],
        "metadata": {
            "title": path.stem,
            "author": "",
            "pages": 1,
        },
    }


def _extract_text_from_binary_doc(raw: bytes) -> str:
    """Extract printable text runs from a legacy .doc binary blob."""
    # Try utf-8 first (some .doc files are actually XML/RTF mislabelled).
    for encoding in ("utf-8", "latin-1"):
        try:
            decoded = raw.decode(encoding)
            return _printable_runs(decoded)
        except UnicodeDecodeError:
            continue
    return ""


def _printable_runs(text: str) -> str:
    """Keep runs of printable characters, collapsing non-printable to spaces."""
    out_chars: list[str] = []
    prev_space = False
    for ch in text:
        if ch.isprintable() and ch not in "\x00\x0b\x0c":
            out_chars.append(ch)
            prev_space = False
        else:
            if not prev_space:
                out_chars.append(" ")
                prev_space = True
    cleaned = "".join(out_chars)
    # Collapse long whitespace runs and drop tiny garbage fragments.
    import re

    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


# ─── TXT ─────────────────────────────────────────────────────────────────


def parse_txt(path: str | Path) -> ParsedFile:
    """Parse a plain-text file. The whole file is a single page."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_bytes().decode("latin-1", errors="ignore")
    except OSError as e:
        raise FileParseError(f"Failed to read text file {path.name}: {e}") from e

    return {
        "text": text,
        "pages": [{"page_num": 1, "text": text}],
        "metadata": {
            "title": path.stem,
            "author": "",
            "pages": 1,
        },
    }


# ─── Markdown ────────────────────────────────────────────────────────────


def parse_md(path: str | Path) -> ParsedFile:
    """Parse a Markdown file. Raw markdown text is preserved verbatim."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_bytes().decode("latin-1", errors="ignore")
    except OSError as e:
        raise FileParseError(f"Failed to read markdown file {path.name}: {e}") from e

    return {
        "text": text,
        "pages": [{"page_num": 1, "text": text}],
        "metadata": {
            "title": path.stem,
            "author": "",
            "pages": 1,
        },
    }


__all__ = [
    "ParsedFile",
    "PageInfo",
    "FileMetadata",
    "FileParseError",
    "SUPPORTED_EXTENSIONS",
    "parse_file",
    "parse_pdf",
    "parse_docx",
    "parse_doc",
    "parse_txt",
    "parse_md",
]
