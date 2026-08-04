"""Tests for the Chat Surface — LLM controller with tool-use protocol."""

from __future__ import annotations

from typing import Any

import pytest
from jarword_core.chat import (
    TOOLS,
    ChatContext,
    ChatController,
    ToolDefinition,
    register_tool,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.project import Project, create_project

# ─── Mock LLM Provider ───────────────────────────────────────────────────


class MockChatProvider:
    """Mock LLM provider for chat testing."""

    def __init__(self, responses: list[str] | None = None):
        self.name = "mock"
        self.model = "mock:chat"
        self._responses = responses or []
        self._call_count = 0
        self._available = True

    def is_available(self) -> bool:
        return self._available

    def generate(self, prompt: str, **kwargs: Any) -> str:
        if self._call_count < len(self._responses):
            resp = self._responses[self._call_count]
            self._call_count += 1
            return resp
        return "I don't have a response for that."


class UnavailableChatProvider:
    """Provider that is never available."""

    name = "unavailable"
    model = "none"

    def is_available(self) -> bool:
        return False

    def generate(self, prompt: str, **kwargs: Any) -> str:
        raise RuntimeError("Provider unavailable")


# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def sample_graph() -> CogGraph:
    """Create a sample CogGraph with a few nodes and edges."""
    nodes = [
        Node(
            id="n1",
            label="Neural Networks",
            kind=NodeKind.concept,
            content="Computational models inspired by biological neurons",
            confidence=0.95,
            provenance=[Provenance(
                document_id="doc1", chunk_id="c1",
                char_start=0, char_end=20, snippet="Neural Networks",
            )],
        ),
        Node(
            id="n2",
            label="Backpropagation",
            kind=NodeKind.method,
            content="Training algorithm for neural networks",
            confidence=0.9,
            provenance=[Provenance(
                document_id="doc1", chunk_id="c2",
                char_start=50, char_end=70, snippet="Backpropagation",
            )],
        ),
        Node(
            id="n3",
            label="Gradient Descent",
            kind=NodeKind.method,
            content="Optimization algorithm",
            confidence=0.85,
            provenance=[Provenance(
                document_id="doc1", chunk_id="c3",
                char_start=80, char_end=100, snippet="Gradient Descent",
            )],
        ),
    ]
    edges = [
        Edge(
            id="e1", src="n1", dst="n2",
            kind=EdgeKind.depends_on, confidence=0.85,
            provenance=[Provenance(
                document_id="doc1", chunk_id="c2",
                char_start=50, char_end=70, snippet="depends on backpropagation",
            )],
        ),
        Edge(
            id="e2", src="n2", dst="n3",
            kind=EdgeKind.depends_on, confidence=0.8,
            provenance=[Provenance(
                document_id="doc1", chunk_id="c3",
                char_start=80, char_end=100, snippet="uses gradient descent",
            )],
        ),
    ]
    return CogGraph(
        project_id="proj1",
        document_ids=["doc1"],
        nodes=nodes,
        edges=edges,
        meta=ExtractionMeta(model="deterministic", provider="deterministic", method="deterministic"),
    )


@pytest.fixture
def sample_project(tmp_path, sample_graph) -> Project:
    """Create a sample project with a graph."""
    project = create_project(path=str(tmp_path / "test-project"), name="test-project")
    store = project.store()
    store.save_graph(sample_graph)
    store.close()
    return project


@pytest.fixture
def chat_context(sample_project, sample_graph) -> ChatContext:
    """Create a chat context with the sample project and graph."""
    return ChatContext(
        project=sample_project,
        graph=sample_graph,
    )


# ─── Tests ───────────────────────────────────────────────────────────────


class TestChatControllerNoProvider:
    """Tests for behavior when no LLM provider is available."""

    def test_no_provider_returns_error(self, chat_context):
        """When no provider is configured, should return an error message."""
        controller = ChatController(provider=None)
        response = controller.chat(chat_context, "What is in the graph?")
        assert response.error == "no_provider"
        assert "no llm provider is available" in response.message.lower()

    def test_unavailable_provider_returns_error(self, chat_context):
        """When provider.is_available() is False, should return error."""
        provider = UnavailableChatProvider()
        controller = ChatController(provider=provider)
        response = controller.chat(chat_context, "What is in the graph?")
        assert response.error == "no_provider"


class TestChatControllerToolParsing:
    """Tests for parsing tool calls from LLM responses."""

    def test_parse_single_tool_call(self):
        """Should parse a single [TOOL: ...] block."""
        controller = ChatController()
        response = 'Let me query the graph. [TOOL: query_graph] {"query": "depends_on:Neural Networks"} [/TOOL]'
        calls = controller._parse_tool_calls(response)
        assert len(calls) == 1
        assert calls[0]["name"] == "query_graph"
        assert calls[0]["args"]["query"] == "depends_on:Neural Networks"

    def test_parse_multiple_tool_calls(self):
        """Should parse multiple tool calls."""
        controller = ChatController()
        response = """[TOOL: get_graph_stats] {} [/TOOL]
[TOOL: detect_contradictions] {} [/TOOL]"""
        calls = controller._parse_tool_calls(response)
        assert len(calls) == 2
        assert calls[0]["name"] == "get_graph_stats"
        assert calls[1]["name"] == "detect_contradictions"

    def test_parse_no_tool_calls(self):
        """Should return empty list when no tool calls present."""
        controller = ChatController()
        calls = controller._parse_tool_calls("Just a regular response with no tools.")
        assert calls == []

    def test_parse_malformed_tool_call(self):
        """Should handle malformed tool calls gracefully."""
        controller = ChatController()
        response = "[TOOL: query_graph] {invalid json} [/TOOL]"
        calls = controller._parse_tool_calls(response)
        assert len(calls) == 1
        assert calls[0]["name"] == "query_graph"
        assert calls[0]["args"] == {}  # empty args on parse failure

    def test_clean_response_removes_tool_markers(self):
        """Should remove [TOOL: ...] blocks from response text."""
        controller = ChatController()
        response = 'Here is the result. [TOOL: query_graph] {"query": "test"} [/TOOL] Done.'
        cleaned = controller._clean_response(response)
        assert "[TOOL:" not in cleaned
        assert "Done." in cleaned


class TestChatControllerToolExecution:
    """Tests for tool execution."""

    def test_get_graph_stats(self, chat_context):
        """get_graph_stats should return correct counts."""
        controller = ChatController()
        result = controller._execute_tool("get_graph_stats", {}, chat_context)
        assert result["total_nodes"] == 3
        assert result["total_edges"] == 2

    def test_get_node(self, chat_context):
        """get_node should return node details."""
        controller = ChatController()
        result = controller._execute_tool("get_node", {"node_id": "n1"}, chat_context)
        assert result["label"] == "Neural Networks"
        assert result["kind"] == "concept"

    def test_get_node_not_found(self, chat_context):
        """get_node should return error for non-existent node."""
        controller = ChatController()
        result = controller._execute_tool("get_node", {"node_id": "nonexistent"}, chat_context)
        assert "error" in result

    def test_detect_contradictions(self, chat_context):
        """detect_contradictions should return a list."""
        controller = ChatController()
        result = controller._execute_tool("detect_contradictions", {}, chat_context)
        assert "count" in result
        assert "contradictions" in result

    def test_unknown_tool(self, chat_context):
        """Unknown tool should return an error."""
        controller = ChatController()
        result = controller._execute_tool("nonexistent_tool", {}, chat_context)
        assert "error" in result


class TestChatControllerIntegration:
    """Integration tests for the full chat flow."""

    def test_chat_with_mock_provider(self, chat_context):
        """Full chat flow with a mock provider that returns a plain response."""
        provider = MockChatProvider(responses=[
            "The graph contains 3 nodes about neural networks, backpropagation, and gradient descent."
        ])
        controller = ChatController(provider=provider)
        response = controller.chat(chat_context, "What is in the graph?")
        assert response.error is None
        assert "neural networks" in response.message.lower() or "3 nodes" in response.message.lower()

    def test_chat_with_tool_call(self, chat_context):
        """Chat flow where the LLM makes a tool call."""
        provider = MockChatProvider(responses=[
            'Let me check the graph stats. [TOOL: get_graph_stats] {} [/TOOL]',
            'The graph has 3 nodes and 2 edges.',
        ])
        controller = ChatController(provider=provider)
        response = controller.chat(chat_context, "How many nodes are there?")
        assert response.error is None
        assert len(response.tool_calls) == 1
        assert response.tool_calls[0]["name"] == "get_graph_stats"

    def test_chat_with_patch_proposal(self, chat_context):
        """Chat flow where the LLM proposes a patch."""
        provider = MockChatProvider(responses=[
            """I'll propose adding a new node. [TOOL: propose_patch] {
                "intent": "Add Deep Learning concept",
                "reason": "User asked about deep learning",
                "verification": "Deep learning is a subset of neural networks",
                "add_nodes": [{"label": "Deep Learning", "kind": "concept", "content": "A subset of ML", "confidence": 0.9}]
            } [/TOOL]""",
            'I have proposed adding a "Deep Learning" concept node.',
        ])
        controller = ChatController(provider=provider)
        response = controller.chat(chat_context, "Add a node for deep learning")
        assert len(response.patch_proposals) == 1
        assert response.patch_proposals[0]["intent"] == "Add Deep Learning concept"

    def test_chat_message_history_preserved(self, chat_context):
        """Chat messages should be preserved in context."""
        provider = MockChatProvider(responses=["Response 1", "Response 2"])
        controller = ChatController(provider=provider)
        controller.chat(chat_context, "Question 1")
        controller.chat(chat_context, "Question 2")
        assert len(chat_context.messages) == 4  # 2 user + 2 assistant


class TestToolDefinitions:
    """Tests for the tool registry."""

    def test_all_tools_registered(self):
        """All built-in tools should be registered."""
        expected_tools = [
            "query_graph", "get_node", "get_graph_stats",
            "propose_patch", "detect_contradictions", "explain_node", "search_web",
        ]
        for name in expected_tools:
            assert name in TOOLS, f"Tool {name} not registered"

    def test_propose_patch_requires_approval(self):
        """propose_patch should require approval."""
        assert TOOLS["propose_patch"].requires_approval is True

    def test_query_graph_does_not_require_approval(self):
        """query_graph should not require approval."""
        assert TOOLS["query_graph"].requires_approval is False

    def test_custom_tool_registration(self):
        """Should be able to register custom tools."""
        tool = ToolDefinition(
            name="custom_tool",
            description="A custom tool",
            parameters={"type": "object", "properties": {}},
        )
        register_tool(tool)
        assert "custom_tool" in TOOLS
