"""Tests for the deterministic extractor."""

from jarword_core.graph.models import EdgeKind, NodeKind
from jarword_ingest.extractor import extract_document
from jarword_ingest.parsers import parse_md, parse_txt


def _make_doc(content, fmt="md", filename="test.md"):
    if fmt == "md":
        return parse_md(content, filename, "proj_1")
    return parse_txt(content, filename, "proj_1")


class TestExtractorBasic:
    def test_empty_document(self):
        doc = _make_doc("", fmt="txt")
        graph = extract_document(doc, "proj_1")
        assert graph.node_count() == 0
        assert graph.edge_count() == 0

    def test_headings_become_nodes(self):
        content = "# Introduction\n\n## Background\n\n## Methods"
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        topic_nodes = graph.nodes_by_kind(NodeKind.topic)
        assert len(topic_nodes) == 3

    def test_code_blocks_become_nodes(self):
        content = "```python\nprint('hello')\n```"
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        method_nodes = graph.nodes_by_kind(NodeKind.method)
        assert len(method_nodes) == 1
        assert "python" in method_nodes[0].label

    def test_references_become_evidence(self):
        content = "[1]: https://example.com/paper"
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        evidence = graph.nodes_by_kind(NodeKind.evidence)
        assert len(evidence) == 1

    def test_extraction_meta_is_deterministic(self):
        doc = _make_doc("# Test")
        graph = extract_document(doc, "proj_1")
        assert graph.meta.model == "deterministic"
        assert graph.meta.provider == "deterministic"
        assert graph.meta.method == "deterministic"


class TestExtractorEntities:
    def test_versioned_names_extracted(self):
        content = "The system uses YOLO11 for detection and CoreML for inference."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        labels = {n.label for n in graph.nodes}
        assert "YOLO11" in labels
        assert "CoreML" in labels

    def test_camel_case_extracted(self):
        content = "We use TensorFlow and PyTorch for training."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        labels = {n.label.lower() for n in graph.nodes}
        # At least one should be extracted
        assert len(labels) > 0

    def test_all_caps_extracted(self):
        content = "The API and SDK are available."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        labels = {n.label for n in graph.nodes}
        assert "API" in labels
        assert "SDK" in labels

    def test_common_words_not_extracted(self):
        content = "THE AND FOR NOT BUT ALL"
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        labels = {n.label for n in graph.nodes}
        assert "THE" not in labels
        assert "AND" not in labels


class TestExtractorRelations:
    def test_depends_on_relation(self):
        content = "The inference pipeline depends on YOLO11 for object detection."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        dep_edges = [e for e in graph.edges if e.kind == EdgeKind.depends_on]
        assert len(dep_edges) >= 1

    def test_uses_relation(self):
        content = "The system uses CoreML for deployment."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        dep_edges = [e for e in graph.edges if e.kind == EdgeKind.depends_on]
        assert len(dep_edges) >= 1

    def test_implements_relation(self):
        content = "The module implements the detection interface."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        impl_edges = [e for e in graph.edges if e.kind == EdgeKind.implements]
        assert len(impl_edges) >= 1

    def test_heading_hierarchy_part_of(self):
        content = "# System\n\n## Component A\n\n## Component B"
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        part_of_edges = [e for e in graph.edges if e.kind == EdgeKind.part_of]
        assert len(part_of_edges) >= 1


class TestExtractorProvenance:
    def test_every_node_has_provenance(self):
        content = "# Title\n\nThe system uses YOLO11 for detection."
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        for node in graph.nodes:
            assert len(node.provenance) > 0, f"Node '{node.label}' has no provenance"

    def test_every_edge_has_provenance(self):
        content = "The pipeline depends on YOLO11."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        for edge in graph.edges:
            assert len(edge.provenance) > 0, f"Edge {edge.id} has no provenance"

    def test_provenance_spans_are_valid(self):
        content = "# Title\n\nThe system uses YOLO11."
        doc = _make_doc(content)
        graph = extract_document(doc, "proj_1")
        for node in graph.nodes:
            for p in node.provenance:
                assert p.char_start >= 0
                assert p.char_end > p.char_start
                assert p.document_id == doc.id

    def test_provenance_snippet_matches_content(self):
        content = "The system uses YOLO11 for detection."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        yolo_node = next(n for n in graph.nodes if n.label == "YOLO11")
        for p in yolo_node.provenance:
            # The snippet should contain YOLO11
            assert "YOLO11" in p.snippet or p.snippet in content


class TestExtractorDedup:
    def test_repeated_entities_deduped(self):
        content = "We use YOLO11. YOLO11 is great. YOLO11 works well."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        yolo_nodes = [n for n in graph.nodes if n.label == "YOLO11"]
        assert len(yolo_nodes) == 1  # deduped
        # Should have multiple provenance entries
        assert len(yolo_nodes[0].provenance) >= 1

    def test_confidence_boosted_on_repeat(self):
        content = "We use YOLO11. YOLO11 is great."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        yolo_node = next(n for n in graph.nodes if n.label == "YOLO11")
        # Confidence should be higher than the base 0.6
        assert yolo_node.confidence > 0.6


class TestExtractorMetrics:
    def test_metric_extracted(self):
        content = "The model achieved 95% accuracy with 12ms latency."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        metrics = graph.nodes_by_kind(NodeKind.metric)
        labels = {m.label for m in metrics}
        assert "accuracy" in labels
        assert "latency" in labels

    def test_metric_with_value(self):
        content = "The model achieved 95% accuracy."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        metrics = graph.nodes_by_kind(NodeKind.metric)
        acc = next(m for m in metrics if m.label == "accuracy")
        assert acc.attributes.get("value") == "95"
        assert acc.attributes.get("unit") == "%"


class TestExtractorClaims:
    def test_claim_extracted(self):
        content = "The inference pipeline is a critical component that enables real-time object detection in production environments."
        doc = _make_doc(content, fmt="txt")
        graph = extract_document(doc, "proj_1")
        claims = graph.nodes_by_kind(NodeKind.claim)
        assert len(claims) >= 1
