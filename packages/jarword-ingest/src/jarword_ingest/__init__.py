"""jarword-ingest — document ingestion and deterministic extraction.

The provenance-bearing transformation pipeline: raw information → structured
cognition. No LLM required. Every node and edge traces to a source span.

```python
from jarword_ingest import ingest_file, ingest_text, parse_file, extract_document
from jarword_ingest.models import Document, Chunk, ChunkKind, DocumentFormat
from jarword_ingest.extractor import DeterministicExtractor
```
"""

from jarword_ingest.extractor import DeterministicExtractor, ExtractorProtocol, extract_document
from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat
from jarword_ingest.parsers import ParseError, parse_file, parse_json, parse_md, parse_txt
from jarword_ingest.pipeline import ingest_file, ingest_text

__all__ = [
    # Models
    "Document", "Chunk", "ChunkKind", "DocumentFormat",
    # Parsers
    "parse_file", "parse_md", "parse_txt", "parse_json", "ParseError",
    # Extractor
    "DeterministicExtractor", "ExtractorProtocol", "extract_document",
    # Pipeline
    "ingest_file", "ingest_text",
]
