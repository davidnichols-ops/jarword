"""Excel and CSV import — ingest spreadsheets and extract graphs.

Parses .xlsx and .csv files into Jarword Documents, then extracts
a CogGraph where:
- Each row becomes a node (kind depends on content)
- Column headers become topic nodes
- Cell relationships become edges
- Numeric cells become metric nodes

Uses openpyxl for Excel and stdlib csv for CSV.
"""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

logger = logging.getLogger(__name__)


def parse_csv(
    path: str | Path,
    filename: str | None = None,
    project_id: str = "",
    delimiter: str = ",",
) -> Document:
    """Parse a CSV file into a Document with chunks.

    Each row becomes a paragraph chunk. The header row becomes a heading chunk.
    Cell values are joined with " | " separators.
    """
    path = Path(path)
    fname = filename or path.name

    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter=delimiter)
        rows = list(reader)

    return _rows_to_document(rows, fname, project_id, source="csv")


def parse_csv_text(
    content: str,
    filename: str = "data.csv",
    project_id: str = "",
    delimiter: str = ",",
) -> Document:
    """Parse CSV text content directly."""
    reader = csv.reader(io.StringIO(content), delimiter=delimiter)
    rows = list(reader)
    return _rows_to_document(rows, filename, project_id, source="csv")


def parse_xlsx(
    path: str | Path,
    filename: str | None = None,
    project_id: str = "",
) -> Document:
    """Parse an Excel file into a Document with chunks.

    Uses openpyxl. Each sheet becomes a section. Each row becomes a paragraph.
    """
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ImportError(
            "openpyxl is required for Excel parsing. Install with: pip install openpyxl"
        ) from None

    path = Path(path)
    fname = filename or path.name
    wb = load_workbook(str(path), read_only=True, data_only=True)

    all_chunks: list[Chunk] = []
    content_parts: list[str] = []
    char_offset = 0
    current_section = ""

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        current_section = sheet_name
        first_row = True

        for row in ws.iter_rows(values_only=True):
            cells = [str(c) if c is not None else "" for c in row]
            if all(c == "" for c in cells):
                continue

            line = " | ".join(cells)
            kind = ChunkKind.heading if first_row else ChunkKind.paragraph
            chunk = Chunk(
                id=f"xlsx_{char_offset}",
                document_id="",
                kind=kind,
                content=line,
                char_start=char_offset,
                char_end=char_offset + len(line),
                section=current_section,
                section_level=1,
                metadata={"sheet": sheet_name, "row": len(content_parts)},
            )
            all_chunks.append(chunk)
            content_parts.append(line)
            char_offset += len(line) + 1
            first_row = False

    wb.close()
    content = "\n".join(content_parts)

    return Document(
        id=f"doc_{path.stem}",
        project_id=project_id,
        filename=fname,
        format=DocumentFormat("xlsx"),
        content=content,
        chunks=all_chunks,
        metadata={"source": "xlsx", "sheets": list(wb.sheetnames)},
    )


def _rows_to_document(
    rows: list[list[str]],
    filename: str,
    project_id: str,
    source: str,
) -> Document:
    """Convert CSV rows into a Document."""
    chunks: list[Chunk] = []
    content_parts: list[str] = []
    char_offset = 0

    for i, row in enumerate(rows):
        cells = [cell.strip() for cell in row]
        if all(c == "" for c in cells):
            continue

        line = " | ".join(cells)
        kind = ChunkKind.heading if i == 0 else ChunkKind.paragraph
        chunk = Chunk(
            id=f"csv_{char_offset}",
            document_id="",
            kind=kind,
            content=line,
            char_start=char_offset,
            char_end=char_offset + len(line),
            section="Data" if i > 0 else "Headers",
            section_level=1,
            metadata={"row": i},
        )
        chunks.append(chunk)
        content_parts.append(line)
        char_offset += len(line) + 1

    content = "\n".join(content_parts)

    return Document(
        id=f"doc_{Path(filename).stem}",
        project_id=project_id,
        filename=filename,
        format=DocumentFormat("csv") if source == "csv" else DocumentFormat("xlsx"),
        content=content,
        chunks=chunks,
        metadata={"source": source, "rows": len(rows)},
    )


# ─── Spreadsheet to Graph Extraction ─────────────────────────────────────


def extract_graph_from_spreadsheet(document: Document, project_id: str = "") -> dict:
    """Extract a graph structure from a spreadsheet document.

    Returns a dict with nodes and edges (not a CogGraph — caller converts).
    - Header cells → topic nodes
    - Row data → entity nodes
    - Cell relationships → edges
    """
    from jarword_core.graph.models import EdgeKind, NodeKind

    nodes: list[dict] = []
    edges: list[dict] = []
    header_labels: list[str] = []

    for chunk in document.chunks:
        cells = [c.strip() for c in chunk.content.split("|")]
        if chunk.kind == ChunkKind.heading:
            # Header row — create topic nodes for each column
            for cell in cells:
                if cell:
                    header_labels.append(cell)
                    nodes.append({
                        "label": cell,
                        "kind": NodeKind.topic.value,
                        "content": f"Column: {cell}",
                        "confidence": 0.9,
                    })
        else:
            # Data row — create entity nodes and link to headers
            for idx, cell in enumerate(cells):
                if not cell:
                    continue
                if idx < len(header_labels):
                    # Link cell value to its column header
                    cell_label = f"{header_labels[idx]}: {cell}"
                    nodes.append({
                        "label": cell_label,
                        "kind": NodeKind.entity.value,
                        "content": cell,
                        "confidence": 0.7,
                    })
                    edges.append({
                        "src_label": cell_label,
                        "dst_label": header_labels[idx],
                        "kind": EdgeKind.part_of.value,
                        "confidence": 0.8,
                    })

    return {"nodes": nodes, "edges": edges}


# ─── Availability checks ─────────────────────────────────────────────────


def is_xlsx_available() -> bool:
    """Check if openpyxl is installed."""
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False
