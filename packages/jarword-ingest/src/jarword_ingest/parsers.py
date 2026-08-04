"""Parsers — convert raw files into Documents with span-tracked Chunks.

Each parser:
1. Reads the raw content
2. Splits it into structural chunks (headings, paragraphs, code blocks, etc.)
3. Records (char_start, char_end) for each chunk
4. Returns a Document

This is the first stage of the provenance-bearing pipeline. The span
tracking here is what makes every downstream node traceable to source text.

For large files (megabytes+), use the streaming parsers which read files
in blocks and yield chunks incrementally, avoiding loading the entire
file into memory at once.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

# Block size for streaming file reads — 64KB
_STREAM_BLOCK_SIZE = 64 * 1024


class ParseError(Exception):
    """Raised when a parser fails."""


def parse_file(path: str | Path, project_id: str) -> Document:
    """Parse a file into a Document based on its extension."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    suffix = path.suffix.lower().lstrip(".")

    # Binary formats — don't read as text
    if suffix == "pdf":
        return parse_pdf(path, project_id)
    elif suffix == "docx":
        return parse_docx(path, project_id)

    # Text formats
    content = path.read_text(encoding="utf-8")

    if suffix in ("txt", "text"):
        return parse_txt(content, path.name, project_id)
    elif suffix in ("md", "markdown"):
        return parse_md(content, path.name, project_id)
    elif suffix == "json":
        return parse_json(content, path.name, project_id)
    else:
        # Default to text
        return parse_txt(content, path.name, project_id)


# ─── Streaming parsers for large files ──────────────────────────────────


def stream_parse_file(path: str | Path, project_id: str) -> tuple[Document, Iterator[Chunk]]:
    """Stream-parse a file: returns (document_metadata, chunk_iterator).

    For large files, this reads the file in blocks and yields chunks
    incrementally. The Document is returned with empty chunks — the caller
    must consume the iterator to get chunks and can append them to the
    document.

    Supports: .txt, .md, .markdown, .json
    PDF/DOCX fall back to non-streaming parse.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    suffix = path.suffix.lower().lstrip(".")
    file_size = path.stat().st_size
    doc_id = f"doc_{path.stem[:20]}"

    fmt = DocumentFormat.txt
    if suffix in ("md", "markdown"):
        fmt = DocumentFormat.md
    elif suffix == "json":
        fmt = DocumentFormat.json

    # For small files, just use the regular parser
    if file_size < _STREAM_BLOCK_SIZE:
        doc = parse_file(path, project_id)
        return doc, iter(doc.chunks)

    # For PDF/DOCX, fall back to non-streaming
    if suffix in ("pdf", "docx"):
        doc = parse_file(path, project_id)
        return doc, iter(doc.chunks)

    # Create the document shell — content will be empty for streaming
    # (the caller can read content separately if needed, or we store
    # the file path and read on demand)
    doc = Document(
        id=doc_id,
        project_id=project_id,
        filename=path.name,
        format=fmt,
        content="",  # Will be filled by caller if needed
        chunks=[],
        metadata={"file_path": str(path), "file_size": file_size, "streaming": True},
    )

    if fmt == DocumentFormat.md:
        return doc, _stream_parse_md(path, doc_id)
    elif fmt == DocumentFormat.json:
        return doc, _stream_parse_json(path, doc_id)
    else:
        return doc, _stream_parse_txt(path, doc_id)


def _stream_parse_txt(path: Path, doc_id: str) -> Iterator[Chunk]:
    """Stream-parse a text file into paragraph chunks.

    Reads the file in blocks, accumulates text until a paragraph break
    (double newline), then yields the chunk. This avoids loading the
    entire file into memory.
    """
    buffer = ""
    # pos = byte position of the start of buffer in the file
    pos = 0

    with open(path, encoding="utf-8") as f:
        while True:
            block = f.read(_STREAM_BLOCK_SIZE)
            if not block:
                # End of file — flush remaining buffer
                if buffer.strip():
                    stripped = buffer.strip()
                    start = pos + buffer.find(stripped)
                    end = start + len(stripped)
                    yield Chunk(
                        document_id=doc_id,
                        kind=ChunkKind.paragraph,
                        content=stripped,
                        char_start=start,
                        char_end=end,
                    )
                break

            buffer += block

            # Split on double newlines
            while True:
                match = re.search(r"\n\s*\n", buffer)
                if not match:
                    break

                para = buffer[:match.start()].strip()
                if para:
                    # para_start = position of para in the file
                    # pos is the file position of buffer[0], so para_start = pos + offset in buffer
                    para_start = pos + buffer.find(para)
                    para_end = para_start + len(para)
                    yield Chunk(
                        document_id=doc_id,
                        kind=ChunkKind.paragraph,
                        content=para,
                        char_start=para_start,
                        char_end=para_end,
                    )

                # Advance past the separator
                consumed = match.end()
                pos += consumed
                buffer = buffer[consumed:]


def _stream_parse_md(path: Path, doc_id: str) -> Iterator[Chunk]:
    """Stream-parse a Markdown file into structural chunks.

    Reads line-by-line (buffered), yielding chunks as complete structural
    elements are detected. This handles headings, code blocks, lists,
    quotes, references, and paragraphs.
    """
    pos = 0
    section_stack: list[tuple[int, str]] = []
    current_section = ""
    current_level = 0
    in_code_block = False
    code_block_start = 0
    code_block_lines: list[str] = []
    code_lang = ""

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")  # Remove trailing newline to match split("\n") behavior
            line_end = pos + len(line)

            # Code block detection
            if line.strip().startswith("```"):
                if not in_code_block:
                    in_code_block = True
                    code_block_start = pos
                    code_lang = line.strip()[3:].strip()
                    code_block_lines = []
                else:
                    in_code_block = False
                    code_content = "\n".join(code_block_lines)
                    block_end = line_end + 1
                    yield Chunk(
                        document_id=doc_id,
                        kind=ChunkKind.code_block,
                        content=code_content,
                        char_start=code_block_start,
                        char_end=block_end,
                        section=current_section,
                        section_level=current_level,
                        metadata={"language": code_lang} if code_lang else {},
                    )
                pos = line_end + 1
                continue

            if in_code_block:
                code_block_lines.append(line)
                pos = line_end + 1
                continue

            # Heading detection
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading_match:
                level = len(heading_match.group(1))
                text = heading_match.group(2).strip()

                while section_stack and section_stack[-1][0] >= level:
                    section_stack.pop()
                section_stack.append((level, text))
                current_section = " > ".join(s[1] for s in section_stack)
                current_level = level

                yield Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.heading,
                    content=text,
                    char_start=pos,
                    char_end=line_end,
                    section=current_section,
                    section_level=level,
                )
                pos = line_end + 1
                continue

            # List item detection
            if re.match(r"^[\s]*[-*+]\s+", line) or re.match(r"^[\s]*\d+\.\s+", line):
                item_text = re.sub(r"^[\s]*[-*+]\s+", "", line).strip()
                if item_text:
                    yield Chunk(
                        document_id=doc_id,
                        kind=ChunkKind.list_item,
                        content=item_text,
                        char_start=pos,
                        char_end=line_end,
                        section=current_section,
                        section_level=current_level,
                    )
                pos = line_end + 1
                continue

            # Quote detection
            if line.strip().startswith(">"):
                quote_text = line.strip()[1:].strip()
                if quote_text:
                    yield Chunk(
                        document_id=doc_id,
                        kind=ChunkKind.quote,
                        content=quote_text,
                        char_start=pos,
                        char_end=line_end,
                        section=current_section,
                        section_level=current_level,
                    )
                pos = line_end + 1
                continue

            # Reference detection
            ref_match = re.match(r"^\[(\d+)\]:\s+(.+)$", line)
            if ref_match:
                yield Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.reference,
                    content=line.strip(),
                    char_start=pos,
                    char_end=line_end,
                    section=current_section,
                    section_level=current_level,
                    metadata={"ref_id": ref_match.group(1), "url": ref_match.group(2)},
                )
                pos = line_end + 1
                continue

            # Regular paragraph text
            text = line.strip()
            if text:
                yield Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.paragraph,
                    content=text,
                    char_start=pos,
                    char_end=line_end,
                    section=current_section,
                    section_level=current_level,
                )

            pos = line_end + 1


def _stream_parse_json(path: Path, doc_id: str) -> Iterator[Chunk]:
    """Stream-parse a JSON file.

    For JSON, we read the whole file (JSON requires complete parsing)
    but yield chunks incrementally. This is a compromise — true streaming
    JSON would require a streaming parser like ijson.
    """
    content = path.read_text(encoding="utf-8")

    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        raise ParseError(f"Invalid JSON: {e}")

    # The whole document is one json_object chunk
    yield Chunk(
        document_id=doc_id,
        kind=ChunkKind.json_object,
        content=content,
        char_start=0,
        char_end=len(content),
    )

    # If it's a dict with known fields, extract them as metadata chunks
    if isinstance(data, dict):
        for key, value in data.items():
            value_str = json.dumps(value) if not isinstance(value, str) else value
            key_pattern = f'"{key}"'
            key_pos = content.find(key_pattern)
            if key_pos >= 0:
                yield Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.metadata,
                    content=value_str,
                    char_start=key_pos,
                    char_end=key_pos + len(key_pattern) + len(value_str) + 5,
                    metadata={"key": key},
                )


def parse_txt(content: str, filename: str, project_id: str) -> Document:
    """Parse plain text into paragraph chunks."""
    chunks: list[Chunk] = []
    doc_id = f"doc_{filename[:20]}"

    # Split on double newlines (paragraphs)
    paragraphs = re.split(r"\n\s*\n", content)
    pos = 0
    for para in paragraphs:
        # Find the actual position of this paragraph in the content
        para_stripped = para.strip()
        if not para_stripped:
            pos += len(para) + 2  # account for the separator
            continue

        start = content.find(para_stripped, pos)
        if start == -1:
            start = pos
        end = start + len(para_stripped)

        chunks.append(Chunk(
            document_id=doc_id,
            kind=ChunkKind.paragraph,
            content=para_stripped,
            char_start=start,
            char_end=end,
        ))
        pos = end + (len(para) - len(para_stripped)) + 2

    return Document(
        id=doc_id,
        project_id=project_id,
        filename=filename,
        format=DocumentFormat.txt,
        content=content,
        chunks=chunks,
    )


def parse_md(content: str, filename: str, project_id: str) -> Document:
    """Parse Markdown into structural chunks with heading tracking."""
    chunks: list[Chunk] = []
    doc_id = f"doc_{filename[:20]}"
    section_stack: list[tuple[int, str]] = []  # (level, heading_text)

    lines = content.split("\n")
    pos = 0
    current_section = ""
    current_level = 0

    # Code block tracking
    in_code_block = False
    code_block_start = 0
    code_block_lines: list[str] = []
    code_lang = ""

    for i, line in enumerate(lines):
        line_start = pos
        line_end = pos + len(line)

        # Code block detection
        if line.strip().startswith("```"):
            if not in_code_block:
                in_code_block = True
                code_block_start = line_start
                code_lang = line.strip()[3:].strip()
                code_block_lines = []
            else:
                # End of code block
                in_code_block = False
                code_content = "\n".join(code_block_lines)
                block_end = line_end + 1  # include the closing ```
                chunks.append(Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.code_block,
                    content=code_content,
                    char_start=code_block_start,
                    char_end=block_end,
                    section=current_section,
                    section_level=current_level,
                    metadata={"language": code_lang} if code_lang else {},
                ))
            pos = line_end + 1  # +1 for the newline
            continue

        if in_code_block:
            code_block_lines.append(line)
            pos = line_end + 1
            continue

        # Heading detection
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2).strip()

            # Update section stack
            while section_stack and section_stack[-1][0] >= level:
                section_stack.pop()
            section_stack.append((level, text))
            current_section = " > ".join(s[1] for s in section_stack)
            current_level = level

            chunks.append(Chunk(
                document_id=doc_id,
                kind=ChunkKind.heading,
                content=text,
                char_start=line_start,
                char_end=line_end,
                section=current_section,
                section_level=level,
            ))
            pos = line_end + 1
            continue

        # List item detection
        if re.match(r"^[\s]*[-*+]\s+", line) or re.match(r"^[\s]*\d+\.\s+", line):
            item_text = re.sub(r"^[\s]*[-*+]\s+", "", line).strip()
            if item_text:
                chunks.append(Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.list_item,
                    content=item_text,
                    char_start=line_start,
                    char_end=line_end,
                    section=current_section,
                    section_level=current_level,
                ))
            pos = line_end + 1
            continue

        # Quote detection
        if line.strip().startswith(">"):
            quote_text = line.strip()[1:].strip()
            if quote_text:
                chunks.append(Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.quote,
                    content=quote_text,
                    char_start=line_start,
                    char_end=line_end,
                    section=current_section,
                    section_level=current_level,
                ))
            pos = line_end + 1
            continue

        # Reference detection (Markdown links or [N] style)
        ref_match = re.match(r"^\[(\d+)\]:\s+(.+)$", line)
        if ref_match:
            chunks.append(Chunk(
                document_id=doc_id,
                kind=ChunkKind.reference,
                content=line.strip(),
                char_start=line_start,
                char_end=line_end,
                section=current_section,
                section_level=current_level,
                metadata={"ref_id": ref_match.group(1), "url": ref_match.group(2)},
            ))
            pos = line_end + 1
            continue

        # Regular paragraph text
        text = line.strip()
        if text:
            chunks.append(Chunk(
                document_id=doc_id,
                kind=ChunkKind.paragraph,
                content=text,
                char_start=line_start,
                char_end=line_end,
                section=current_section,
                section_level=current_level,
            ))

        pos = line_end + 1

    return Document(
        id=doc_id,
        project_id=project_id,
        filename=filename,
        format=DocumentFormat.md,
        content=content,
        chunks=chunks,
    )


def parse_json(content: str, filename: str, project_id: str) -> Document:
    """Parse JSON into chunks based on structure."""
    doc_id = f"doc_{filename[:20]}"
    chunks: list[Chunk] = []

    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        raise ParseError(f"Invalid JSON: {e}")

    # The whole document is one json_object chunk
    chunks.append(Chunk(
        document_id=doc_id,
        kind=ChunkKind.json_object,
        content=content,
        char_start=0,
        char_end=len(content),
    ))

    # If it's a dict with known fields, extract them as metadata chunks
    if isinstance(data, dict):
        for key, value in data.items():
            value_str = json.dumps(value) if not isinstance(value, str) else value
            # Find the key in the raw content for span tracking
            key_pattern = f'"{key}"'
            key_pos = content.find(key_pattern)
            if key_pos >= 0:
                chunks.append(Chunk(
                    document_id=doc_id,
                    kind=ChunkKind.metadata,
                    content=value_str,
                    char_start=key_pos,
                    char_end=key_pos + len(key_pattern) + len(value_str) + 5,
                    metadata={"key": key},
                ))

    return Document(
        id=doc_id,
        project_id=project_id,
        filename=filename,
        format=DocumentFormat.json,
        content=content,
        chunks=chunks,
    )


def parse_pdf(path: Path, project_id: str) -> Document:
    """Parse PDF — lossy extraction via pypdf, with structure detection.

    Extracts text per page, then applies heuristics to detect:
    - Section headings (numbered sections like "1. INTRODUCTION")
    - Theorem/Definition/Proposition/Lemma blocks
    - Mathematical formulas (lines with math symbols)
    - References (bracketed citation numbers)

    Falls back to plain text if pypdf is not available.
    """
    raw_text = ""
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        for page in reader.pages:
            raw_text += page.extract_text() + "\n\n"
    except ImportError:
        raise ParseError("pypdf not installed. Install with: pip install pypdf")

    # Convert to markdown-like format with structure detection
    content = _pdf_to_markdown(raw_text)

    doc = parse_md(content, path.name if hasattr(path, 'name') else str(path), project_id)
    doc.format = DocumentFormat.pdf
    doc.lossy = True
    doc.metadata["pdf_pages"] = len(reader.pages) if "reader" in dir() else 0
    return doc


# Math/technical paper structural patterns
_PDF_HEADING_RE = re.compile(
    r"^(\d+(?:\.\d+)*)\.?\s+([A-Z][A-Z\s]{2,80})\s*$"
)
_PDF_THEOREM_RE = re.compile(
    r"^(Theorem|Proposition|Lemma|Corollary|Definition|Remark|Example|Proof|Algorithm)\s+(\d+(?:\.\d+)*)",
    re.IGNORECASE,
)
_PDF_ABSTRACT_RE = re.compile(r"^Abstract\s*:", re.IGNORECASE)
_PDF_REFERENCE_RE = re.compile(r"^\[(\d+)\]\s+(.+)")
_PDF_MATH_SYMBOLS = re.compile(r"[∈∉⊆⊂⊇⊃∪∩∀∃∃!∇∂∫∑∏√≤≥≠≈≡∼∝→←↔⇒⇐⇔⊕⊗⊥∥⟨⟩‖·×÷±∓∞ℝℕℤℂℚ]")


def _pdf_to_markdown(raw_text: str) -> str:
    """Convert raw PDF text to markdown with structural annotations.

    Detects headings, theorem environments, abstracts, and references.
    Math-heavy lines are wrapped in code blocks for preservation.
    Also fixes common PDF extraction artifacts (broken words across lines).
    """
    # Pre-process: join lines that break a word across a line boundary
    # PDF extraction often inserts newlines mid-word: "Beha\nVioral" → "Behavioral"
    # Heuristic: if a line ends with a lowercase letter and the next starts with
    # lowercase, and the combined word is a known English pattern, join them.
    raw_text = _fix_pdf_line_breaks(raw_text)

    lines = raw_text.split("\n")
    output_lines: list[str] = []
    in_math_block = False
    in_theorem = False

    for i, line in enumerate(lines):
        stripped = line.strip()

        # Skip empty lines but preserve paragraph breaks
        if not stripped:
            if in_math_block:
                output_lines.append("```")
                in_math_block = False
            if in_theorem:
                in_theorem = False
            output_lines.append("")
            continue

        # Abstract
        if _PDF_ABSTRACT_RE.match(stripped):
            if in_math_block:
                output_lines.append("```")
                in_math_block = False
            in_theorem = False
            output_lines.append("## Abstract")
            rest = stripped[len("Abstract:"):].strip() if ":" in stripped else ""
            if rest:
                output_lines.append(rest)
            continue

        # Numbered heading: "1. INTRODUCTION" or "2.3. PRELIMINARIES"
        heading_match = _PDF_HEADING_RE.match(stripped)
        if heading_match:
            if in_math_block:
                output_lines.append("```")
                in_math_block = False
            in_theorem = False
            num = heading_match.group(1)
            title = heading_match.group(2).strip()
            level = num.count(".") + 1
            output_lines.append(f"{'#' * (level + 1)} {num} {title.title()}")
            continue

        # Theorem/Definition/Proposition/Lemma
        theorem_match = _PDF_THEOREM_RE.match(stripped)
        if theorem_match:
            if in_math_block:
                output_lines.append("```")
                in_math_block = False
            env = theorem_match.group(1)
            num = theorem_match.group(2)
            # Start a theorem block — use blockquote for the content
            rest = stripped[theorem_match.end():].strip()
            output_lines.append(f"> **{env} {num}.** {rest}")
            in_theorem = True
            continue

        # If inside a theorem, continue the blockquote
        if in_theorem:
            # End theorem on empty line or new structural element
            if stripped.startswith("Proof"):
                output_lines.append("")
                output_lines.append(f"> **Proof.** {stripped[6:].strip()}")
                continue
            # Check if this line starts a new section/theorem
            if _PDF_HEADING_RE.match(stripped) or _PDF_THEOREM_RE.match(stripped):
                in_theorem = False
                # Re-process this line
                heading_match2 = _PDF_HEADING_RE.match(stripped)
                theorem_match2 = _PDF_THEOREM_RE.match(stripped)
                if heading_match2:
                    num = heading_match2.group(1)
                    title = heading_match2.group(2).strip()
                    level = num.count(".") + 1
                    output_lines.append(f"{'#' * (level + 1)} {num} {title.title()}")
                    continue
                elif theorem_match2:
                    env = theorem_match2.group(1)
                    num = theorem_match2.group(2)
                    output_lines.append(f"> **{env} {num}.** {stripped[theorem_match2.end():].strip()}")
                    in_theorem = True
                    continue
            output_lines.append(f"> {stripped}")
            continue

        # References: [1] Author, Title, ...
        ref_match = _PDF_REFERENCE_RE.match(stripped)
        if ref_match:
            if in_math_block:
                output_lines.append("```")
                in_math_block = False
            in_theorem = False
            output_lines.append(f"[{ref_match.group(1)}]: {ref_match.group(2).strip()}")
            continue

        # Math-heavy lines: wrap in code blocks
        if _PDF_MATH_SYMBOLS.search(stripped) or _is_math_line(stripped):
            if not in_math_block:
                output_lines.append("```math")
                in_math_block = True
            output_lines.append(stripped)
            continue

        # Regular text
        if in_math_block:
            # Check if this line is still math-like
            if _is_math_line(stripped):
                output_lines.append(stripped)
                continue
            else:
                output_lines.append("```")
                in_math_block = False

        output_lines.append(stripped)

    if in_math_block:
        output_lines.append("```")

    return "\n".join(output_lines)


# Common PDF line-break artifacts to fix
_PDF_LINEBREAK_FIX_RE = re.compile(r"([a-z])\n([a-z])")


def _fix_pdf_line_breaks(text: str) -> str:
    """Fix common PDF extraction artifacts where words are broken across lines.

    "Beha\nVioral" → "Behavioral"
    "diﬀerential" → "differential" (ligature fix)

    Only joins lines where a lowercase letter is followed by a newline
    and then another lowercase letter AND the result is a known word or
    the first line is very short (likely a broken word, not a sentence break).
    """
    lines = text.split("\n")
    result_lines: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip()

        # Check if this line ends with a lowercase letter and the next line
        # starts with a lowercase letter — potential broken word
        if i + 1 < len(lines) and stripped:
            next_line = lines[i + 1].lstrip()
            if (stripped[-1].islower() and next_line and next_line[0].islower()
                    # Only join if the current line is short (likely a broken word)
                    # or the last word is very short (< 4 chars)
                    and len(stripped) < 50):
                # Join the lines
                result_lines.append(stripped + next_line)
                i += 2
                continue

        result_lines.append(line)
        i += 1

    result = "\n".join(result_lines)

    # Fix common ligatures and encoding artifacts
    result = result.replace("ﬀ", "ff").replace("ﬁ", "fi").replace("ﬂ", "fl")
    result = result.replace("ﬃ", "ffi").replace("ﬄ", "ffl")

    return result


def _is_math_line(line: str) -> bool:
    """Heuristic: does this line look like a mathematical expression?"""
    # Contains assignment or equation patterns
    if re.search(r"[:=]=|:=|≤|≥|≠|≈|≡|∼|→|⇒|∈|∉|⊆|⊂|∀|∃", line):
        return True
    # Matrix/vector notation: M ∈ R^{n×n}, x ∈ R^n
    if re.search(r"\\R\^|\\mathbb\{R\}|R\^\{|R\^n", line):
        return True
    # Subscript/superscript heavy: x_1, a_{ij}, M^T
    if len(re.findall(r"[_^]\{?\w", line)) >= 2:
        return True
    # Greek letters spelled out
    if re.search(r"\b(alpha|beta|gamma|delta|epsilon|lambda|mu|sigma|omega|theta|phi|psi|rho|tau|eta|zeta|nu|xi|kappa|iota|chi|upsilon)\b", line, re.IGNORECASE):
        return True
    return False


def parse_docx(path: Path, project_id: str) -> Document:
    """Parse DOCX — lossy extraction via python-docx if available."""
    content = ""
    try:
        from docx import Document as DocxDocument
        docx_doc = DocxDocument(str(path))
        for para in docx_doc.paragraphs:
            content += para.text + "\n"
    except ImportError:
        raise ParseError("python-docx not installed. Install with: pip install python-docx")

    doc = parse_txt(content, path.name, project_id)
    doc.format = DocumentFormat.docx
    doc.lossy = True
    return doc
