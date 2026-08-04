"""Tests for the ingestion parsers."""

import pytest
from jarword_ingest.models import ChunkKind, DocumentFormat
from jarword_ingest.parsers import ParseError, parse_json, parse_md, parse_txt


class TestParseTxt:
    def test_basic_paragraphs(self):
        content = "First paragraph.\n\nSecond paragraph.\n\nThird."
        doc = parse_txt(content, "test.txt", "proj_1")
        assert doc.format == DocumentFormat.txt
        assert doc.chunk_count == 3
        assert doc.chunks[0].content == "First paragraph."
        assert doc.chunks[1].content == "Second paragraph."

    def test_empty_content(self):
        doc = parse_txt("", "empty.txt", "p")
        assert doc.chunk_count == 0

    def test_single_paragraph(self):
        doc = parse_txt("Just one paragraph.", "one.txt", "p")
        assert doc.chunk_count == 1
        assert doc.chunks[0].content == "Just one paragraph."

    def test_span_tracking(self):
        content = "First.\n\nSecond."
        doc = parse_txt(content, "test.txt", "p")
        for chunk in doc.chunks:
            assert chunk.char_start >= 0
            assert chunk.char_end > chunk.char_start
            # The snippet should be findable in the content
            assert content[chunk.char_start:chunk.char_end].strip() == chunk.content

    def test_whitespace_only_paragraphs_skipped(self):
        content = "Real text.\n\n   \n\nMore text."
        doc = parse_txt(content, "test.txt", "p")
        # Should have 2 chunks (whitespace-only paragraph skipped)
        assert doc.chunk_count == 2


class TestParseMd:
    def test_headings(self):
        content = "# Title\n\nSome text.\n\n## Subtitle\n\nMore text."
        doc = parse_md(content, "test.md", "p")
        headings = doc.chunks_by_kind(ChunkKind.heading)
        assert len(headings) == 2
        assert headings[0].content == "Title"
        assert headings[0].section_level == 1
        assert headings[1].content == "Subtitle"
        assert headings[1].section_level == 2

    def test_heading_section_path(self):
        content = "# A\n\n## B\n\nText under B."
        doc = parse_md(content, "test.md", "p")
        headings = doc.chunks_by_kind(ChunkKind.heading)
        assert headings[1].section == "A > B"

    def test_code_blocks(self):
        content = "Some text.\n\n```python\nprint('hello')\n```\n\nMore text."
        doc = parse_md(content, "test.md", "p")
        code_blocks = doc.chunks_by_kind(ChunkKind.code_block)
        assert len(code_blocks) == 1
        assert code_blocks[0].content == "print('hello')"
        assert code_blocks[0].metadata.get("language") == "python"

    def test_list_items(self):
        content = "# List\n\n- First item\n- Second item\n- Third item"
        doc = parse_md(content, "test.md", "p")
        items = doc.chunks_by_kind(ChunkKind.list_item)
        assert len(items) == 3
        assert items[0].content == "First item"

    def test_numbered_list(self):
        content = "1. First\n2. Second\n3. Third"
        doc = parse_md(content, "test.md", "p")
        items = doc.chunks_by_kind(ChunkKind.list_item)
        assert len(items) == 3

    def test_quotes(self):
        content = "> This is a quote."
        doc = parse_md(content, "test.md", "p")
        quotes = doc.chunks_by_kind(ChunkKind.quote)
        assert len(quotes) == 1
        assert quotes[0].content == "This is a quote."

    def test_references(self):
        content = "[1]: https://example.com/paper"
        doc = parse_md(content, "test.md", "p")
        refs = doc.chunks_by_kind(ChunkKind.reference)
        assert len(refs) == 1
        assert refs[0].metadata.get("ref_id") == "1"
        assert refs[0].metadata.get("url") == "https://example.com/paper"

    def test_span_accuracy(self):
        content = "# Heading\n\nParagraph text."
        doc = parse_md(content, "test.md", "p")
        for chunk in doc.chunks:
            assert chunk.char_start >= 0
            assert chunk.char_end <= len(content)

    def test_mixed_content(self):
        content = """# Title

Some paragraph text.

## Section

- List item 1
- List item 2

```python
code = True
```

> A quote

[1]: https://example.com
"""
        doc = parse_md(content, "test.md", "p")
        assert len(doc.chunks_by_kind(ChunkKind.heading)) == 2
        assert len(doc.chunks_by_kind(ChunkKind.paragraph)) >= 1
        assert len(doc.chunks_by_kind(ChunkKind.list_item)) == 2
        assert len(doc.chunks_by_kind(ChunkKind.code_block)) == 1
        assert len(doc.chunks_by_kind(ChunkKind.quote)) == 1
        assert len(doc.chunks_by_kind(ChunkKind.reference)) == 1


class TestParseJson:
    def test_basic_json(self):
        content = '{"name": "test", "value": 42}'
        doc = parse_json(content, "data.json", "p")
        assert doc.format == DocumentFormat.json
        assert doc.chunk_count >= 1
        assert doc.chunks[0].kind == ChunkKind.json_object

    def test_json_with_metadata_chunks(self):
        content = '{"name": "test", "version": "1.0"}'
        doc = parse_json(content, "data.json", "p")
        metadata_chunks = doc.chunks_by_kind(ChunkKind.metadata)
        assert len(metadata_chunks) == 2

    def test_invalid_json_raises(self):
        with pytest.raises(ParseError):
            parse_json("{invalid json}", "bad.json", "p")

    def test_json_array(self):
        content = '[1, 2, 3]'
        doc = parse_json(content, "arr.json", "p")
        assert doc.chunk_count >= 1
