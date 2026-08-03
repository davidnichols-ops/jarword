"""Document models for the ingestion pipeline.

A Document is the raw information stage of the pipeline. It is split into
Chunks, each with character span tracking. Chunks are the unit of
provenance — every node and edge in the CogGraph traces back to a chunk
span.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DocumentFormat(str, Enum):
    txt = "txt"
    md = "md"
    json = "json"
    pdf = "pdf"
    docx = "docx"
    csv = "csv"
    xlsx = "xlsx"


class ChunkKind(str, Enum):
    """The structural type of a chunk."""

    heading = "heading"
    paragraph = "paragraph"
    code_block = "code_block"
    list_item = "list_item"
    quote = "quote"
    table = "table"
    reference = "reference"
    metadata = "metadata"
    json_object = "json_object"
    other = "other"


class Chunk(BaseModel):
    """A unit of text with span tracking.

    Chunks are the atomic unit of provenance. When the extractor produces a
    node from a chunk, it records (chunk_id, char_start, char_end) so the UI
    can highlight the exact source text.
    """

    id: str = Field(default_factory=lambda: f"c_{uuid.uuid4().hex[:10]}")
    document_id: str
    kind: ChunkKind = ChunkKind.paragraph
    content: str
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)
    section: str = ""  # heading path, e.g. "Introduction > Background"
    section_level: int = 0  # heading depth
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def length(self) -> int:
        return self.char_end - self.char_start


class Document(BaseModel):
    """An ingested document with its chunks.

    The document is the raw information stage. The extractor transforms it
    into a CogGraph (structured cognition stage). Every node/edge in the
    graph carries provenance pointing back to a chunk in this document.
    """

    id: str = Field(default_factory=lambda: f"doc_{uuid.uuid4().hex[:10]}")
    project_id: str
    filename: str
    format: DocumentFormat = DocumentFormat.txt
    content: str
    chunks: list[Chunk] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    lossy: bool = False  # True for PDF/DOCX (extraction may lose formatting)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)

    @property
    def char_count(self) -> int:
        return len(self.content)

    def chunk_by_id(self, chunk_id: str) -> Chunk | None:
        for c in self.chunks:
            if c.id == chunk_id:
                return c
        return None

    def chunks_by_kind(self, kind: ChunkKind) -> list[Chunk]:
        return [c for c in self.chunks if c.kind == kind]

    def chunks_by_section(self, section: str) -> list[Chunk]:
        return [c for c in self.chunks if c.section == section]
