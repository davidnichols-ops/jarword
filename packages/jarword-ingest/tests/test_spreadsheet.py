"""Tests for spreadsheet (CSV/Excel) import."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from jarword_ingest.models import ChunkKind, DocumentFormat
from jarword_ingest.spreadsheet import (
    extract_graph_from_spreadsheet,
    is_xlsx_available,
    parse_csv,
    parse_csv_text,
    parse_xlsx,
)


class TestCSVParser:
    def test_parse_csv_basic(self, tmp_path):
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("Name,Age,City\nAlice,30,NYC\nBob,25,LA\n")

        doc = parse_csv(csv_path)

        assert doc.filename == "test.csv"
        assert len(doc.chunks) == 3  # header + 2 rows
        assert doc.chunks[0].kind == ChunkKind.heading
        assert doc.chunks[1].kind == ChunkKind.paragraph

    def test_parse_csv_preserves_content(self, tmp_path):
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("A,B\n1,2\n")

        doc = parse_csv(csv_path)
        assert "A" in doc.content
        assert "B" in doc.content
        assert "1" in doc.content

    def test_parse_csv_text(self):
        doc = parse_csv_text("X,Y\nfoo,bar\n", filename="data.csv")
        assert len(doc.chunks) == 2
        assert doc.chunks[0].kind == ChunkKind.heading

    def test_parse_csv_skips_empty_rows(self, tmp_path):
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("A,B\n1,2\n\n3,4\n")

        doc = parse_csv(csv_path)
        # 1 header + 2 data rows (empty row skipped)
        assert len(doc.chunks) == 3

    def test_parse_csv_custom_delimiter(self, tmp_path):
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("A;B\n1;2\n")

        doc = parse_csv(csv_path, delimiter=";")
        assert len(doc.chunks) == 2
        assert "A" in doc.chunks[0].content

    def test_parse_csv_offsets(self, tmp_path):
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("A,B\n1,2\n")

        doc = parse_csv(csv_path)
        for chunk in doc.chunks:
            assert chunk.char_start >= 0
            assert chunk.char_end > chunk.char_start


class TestXLSXParser:
    def test_parse_xlsx_raises_without_openpyxl(self, tmp_path):
        path = tmp_path / "test.xlsx"
        path.write_text("fake")

        with patch("builtins.__import__", side_effect=ImportError("no openpyxl")):
            with pytest.raises(ImportError, match="openpyxl"):
                parse_xlsx(path)

    def test_parse_xlsx_creates_document(self, tmp_path):
        path = tmp_path / "test.xlsx"
        path.write_text("fake")

        mock_ws = MagicMock()
        mock_ws.iter_rows.return_value = [
            ("Name", "Age"),
            ("Alice", 30),
            ("Bob", 25),
        ]

        mock_wb = MagicMock()
        mock_wb.sheetnames = ["Sheet1"]
        mock_wb.__getitem__ = MagicMock(return_value=mock_ws)
        mock_wb.close = MagicMock()

        with patch.dict("sys.modules", {"openpyxl": MagicMock(load_workbook=MagicMock(return_value=mock_wb))}):
            doc = parse_xlsx(path)

        assert len(doc.chunks) == 3
        assert doc.chunks[0].kind == ChunkKind.heading

    def test_is_xlsx_available(self):
        assert isinstance(is_xlsx_available(), bool)


class TestGraphExtraction:
    def test_extract_graph_from_spreadsheet(self):
        """Should extract nodes and edges from spreadsheet data."""
        doc = parse_csv_text("Name,Age\nAlice,30\nBob,25\n")

        result = extract_graph_from_spreadsheet(doc)

        # Should have topic nodes for headers + entity nodes for cells
        assert len(result["nodes"]) > 0
        labels = [n["label"] for n in result["nodes"]]
        assert "Name" in labels
        assert "Age" in labels

    def test_extract_graph_creates_edges(self):
        """Should create edges between cell values and headers."""
        doc = parse_csv_text("Name,Age\nAlice,30\n")

        result = extract_graph_from_spreadsheet(doc)
        assert len(result["edges"]) > 0

    def test_extract_graph_empty_doc(self):
        """Should handle empty documents."""
        from jarword_ingest.models import Document
        doc = Document(
            id="d", project_id="p", filename="empty.csv",
            format=DocumentFormat.csv, content="", chunks=[],
        )
        result = extract_graph_from_spreadsheet(doc)
        assert len(result["nodes"]) == 0
        assert len(result["edges"]) == 0
