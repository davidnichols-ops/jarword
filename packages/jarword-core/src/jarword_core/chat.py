"""Chat Surface — LLM controller with tool-use protocol.

This module implements the chat interface that lets users talk to an LLM
about their cognitive graph. The LLM can:
- Answer questions about the graph
- Propose GraphPatches (with user approval)
- Create views (grid, document, canvas)
- Search the web for citations
- Run cognitive operations (reasoning, contradiction detection, etc.)

The chat uses a tool-use protocol: the LLM generates structured tool calls,
the server executes them, and results are fed back to the LLM.

Design principles:
- Human-in-the-loop: patches are proposed, not auto-applied
- Streaming: responses stream token-by-token
- Context-aware: the LLM knows the current graph state
- Provider-agnostic: works with Ollama, MLX, OpenAI-compatible
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from jarword_core.graph.models import CogGraph
from jarword_core.graph.view import GraphView
from jarword_core.project import Project

logger = logging.getLogger(__name__)


# ─── Chat Message Types ──────────────────────────────────────────────────


@dataclass
class ChatMessage:
    """A single message in the chat conversation."""
    role: str  # "user", "assistant", "tool", "system"
    content: str
    tool_call: dict[str, Any] | None = None  # tool name + args if assistant made a call
    tool_result: Any | None = None  # result if this is a tool response


@dataclass
class ChatContext:
    """Context passed to the LLM for each chat turn."""
    project: Project
    graph: CogGraph
    selected_node_id: str | None = None
    active_surface: str = "graph"  # "graph", "document", "grid", "canvas"
    messages: list[ChatMessage] = field(default_factory=list)


@dataclass
class ChatResponse:
    """Response from the chat controller."""
    message: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    patch_proposals: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


# ─── Tool Definitions ────────────────────────────────────────────────────


@dataclass
class ToolDefinition:
    """Definition of a tool the LLM can call."""
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema
    requires_approval: bool = False  # if True, user must approve before execution


# Tool registry
TOOLS: dict[str, ToolDefinition] = {}


def register_tool(tool: ToolDefinition) -> None:
    TOOLS[tool.name] = tool


# Built-in tools
register_tool(ToolDefinition(
    name="query_graph",
    description="Query the cognitive graph. Supports: depends_on:X, kind:tool, search:YOLO, path:X->Y, active, superseded",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The query string"}
        },
        "required": ["query"],
    },
))

register_tool(ToolDefinition(
    name="get_node",
    description="Get details of a specific node by ID",
    parameters={
        "type": "object",
        "properties": {
            "node_id": {"type": "string", "description": "The node ID"}
        },
        "required": ["node_id"],
    },
))

register_tool(ToolDefinition(
    name="get_graph_stats",
    description="Get statistics about the current graph (node count, edge count, kind distribution)",
    parameters={"type": "object", "properties": {}},
))

register_tool(ToolDefinition(
    name="propose_patch",
    description="Propose a GraphPatch to modify the graph. REQUIRES USER APPROVAL. The patch must include intent, reason, verification, and provenance.",
    parameters={
        "type": "object",
        "properties": {
            "intent": {"type": "string", "description": "What the patch intends to do"},
            "reason": {"type": "string", "description": "Why this change is needed"},
            "verification": {"type": "string", "description": "How the change was verified"},
            "add_nodes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "kind": {"type": "string"},
                        "content": {"type": "string"},
                        "confidence": {"type": "number"},
                    },
                },
            },
            "add_edges": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "src_label": {"type": "string"},
                        "dst_label": {"type": "string"},
                        "kind": {"type": "string"},
                        "confidence": {"type": "number"},
                    },
                },
            },
        },
        "required": ["intent", "reason", "verification"],
    },
    requires_approval=True,
))

register_tool(ToolDefinition(
    name="detect_contradictions",
    description="Detect contradictions in the current graph",
    parameters={"type": "object", "properties": {}},
))

register_tool(ToolDefinition(
    name="explain_node",
    description="Get an explanation for why a node exists (evidence chain, reasoning trace)",
    parameters={
        "type": "object",
        "properties": {
            "node_id": {"type": "string", "description": "The node ID to explain"}
        },
        "required": ["node_id"],
    },
))

register_tool(ToolDefinition(
    name="search_web",
    description="Search the web for information (requires internet connection). Returns search results.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query"}
        },
        "required": ["query"],
    },
))


# ─── LLM Provider Interface (reused from llm_extractor) ──────────────────


class ChatLLMProvider(Protocol):
    """Minimal interface for chat LLM providers."""
    name: str
    model: str

    def is_available(self) -> bool: ...
    def generate(self, prompt: str, **kwargs: Any) -> str: ...


# ─── System Prompt ───────────────────────────────────────────────────────


_SYSTEM_PROMPT = """You are Jarword, an AI assistant for Jarword, a local-first cognitive computing environment. You help users understand their documents through a cognitive graph (CogGraph).

You have access to tools that let you query and modify the graph. When you need information, call a tool. When you want to modify the graph, propose a patch (the user will approve it).

Current context:
- Project: {project_name}
- Graph: {node_count} nodes, {edge_count} edges
- Active surface: {active_surface}
{selected_node_info}

Available tools:
{tools_description}

Rules:
1. Always use tools to get information about the graph — don't guess.
2. When proposing patches, clearly explain what will change and why.
3. Be concise. Users want answers, not essays.
4. If you don't know something, say so.
5. When the user asks about a specific node, use get_node or explain_node.
6. When the user asks "what depends on X?", use query_graph with "depends_on:X".
7. When the user asks to add something, use propose_patch.
8. Format tool calls as: [TOOL: tool_name] {{\"arg\": \"value\"}} [/TOOL]
"""


# ─── Chat Controller ─────────────────────────────────────────────────────


class ChatController:
    """Controls the chat conversation, executing tool calls and managing context."""

    def __init__(self, provider: ChatLLMProvider | None = None):
        self.provider = provider

    def chat(self, context: ChatContext, user_message: str) -> ChatResponse:
        """Process a user message and return a response."""
        if self.provider is None or not self.provider.is_available():
            return ChatResponse(
                message="I'm sorry, but no LLM provider is available. Please configure Ollama, MLX, or an OpenAI-compatible provider to use the chat controller.",
                error="no_provider",
            )

        # Build the system prompt with current context
        system_prompt = self._build_system_prompt(context)

        # Add user message to context
        context.messages.append(ChatMessage(role="user", content=user_message))

        # Build the full prompt
        full_prompt = self._build_full_prompt(system_prompt, context.messages)

        # Generate response
        try:
            response_text = self.provider.generate(full_prompt, temperature=0.3, max_tokens=2000)
        except Exception as e:
            return ChatResponse(message="", error=f"LLM generation failed: {e}")

        # Parse tool calls from response
        tool_calls = self._parse_tool_calls(response_text)
        patch_proposals: list[dict[str, Any]] = []

        # Execute non-approval tools immediately
        tool_results: list[dict[str, Any]] = []
        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc["args"]
            tool_def = TOOLS.get(tool_name)

            if tool_def is None:
                tool_results.append({"tool": tool_name, "error": f"Unknown tool: {tool_name}"})
                continue

            if tool_def.requires_approval:
                # Don't execute — just collect as a proposal
                if tool_name == "propose_patch":
                    patch_proposals.append(tool_args)
                tool_results.append({"tool": tool_name, "result": "Proposal created. Awaiting user approval."})
            else:
                # Execute immediately
                result = self._execute_tool(tool_name, tool_args, context)
                tool_results.append({"tool": tool_name, "result": result})

        # If there were tool calls, feed results back to LLM for a natural response
        if tool_calls:
            tool_summary_lines = []
            for r in tool_results:
                result_val = r.get('result', r.get('error', ''))
                result_json = json.dumps(result_val)[:500]
                tool_summary_lines.append(f"[Tool: {r['tool']}] Result: {result_json}]")
            tool_summary = "\n".join(tool_summary_lines)
            followup_prompt = f"{full_prompt}\n\nAssistant response: {response_text}\n\nTool results:\n{tool_summary}\n\nNow provide a natural language summary of the results for the user:"
            try:
                final_response = self.provider.generate(followup_prompt, temperature=0.3, max_tokens=1000)
                # Clean up the response (remove any remaining tool call markers)
                message = self._clean_response(final_response)
            except Exception:
                # If followup fails, use the original response
                message = self._clean_response(response_text)
        else:
            message = self._clean_response(response_text)

        # Add assistant message to context
        context.messages.append(ChatMessage(role="assistant", content=message, tool_call=tool_calls[0] if tool_calls else None))

        return ChatResponse(
            message=message,
            tool_calls=tool_calls,
            patch_proposals=patch_proposals,
        )

    def _build_system_prompt(self, context: ChatContext) -> str:
        """Build the system prompt with current graph context."""
        graph = context.graph
        selected_info = ""
        if context.selected_node_id:
            node = next((n for n in graph.nodes if n.id == context.selected_node_id), None)
            if node:
                selected_info = f"- Selected node: {node.label} ({node.kind.value})"

        tools_desc = "\n".join(
            f"- {t.name}: {t.description}" for t in TOOLS.values()
        )

        return _SYSTEM_PROMPT.format(
            project_name=context.project.name,
            node_count=graph.node_count(),
            edge_count=graph.edge_count(),
            active_surface=context.active_surface,
            selected_node_info=selected_info,
            tools_description=tools_desc,
        )

    def _build_full_prompt(self, system_prompt: str, messages: list[ChatMessage]) -> str:
        """Build the full prompt from system + message history."""
        parts = [system_prompt, ""]
        for msg in messages[-10:]:  # last 10 messages for context window
            if msg.role == "user":
                parts.append(f"User: {msg.content}")
            elif msg.role == "assistant":
                parts.append(f"Assistant: {msg.content}")
        parts.append("Assistant:")
        return "\n".join(parts)

    def _parse_tool_calls(self, response: str) -> list[dict[str, Any]]:
        """Parse tool calls from the LLM response."""
        calls = []
        # Pattern: [TOOL: tool_name] {"arg": "value"} [/TOOL]
        # Use DOTALL and non-greedy to handle multi-line and nested braces
        pattern = r"\[TOOL:\s*(\w+)\]\s*(\{.*?\})\s*\[/TOOL\]"
        matches = re.finditer(pattern, response, re.DOTALL)
        for match in matches:
            tool_name = match.group(1)
            try:
                args = json.loads(match.group(2))
            except json.JSONDecodeError:
                args = {}
            calls.append({"name": tool_name, "args": args})
        return calls

    def _clean_response(self, response: str) -> str:
        """Remove tool call markers from the response text."""
        # Remove [TOOL: ...] [/TOOL] blocks
        cleaned = re.sub(r"\[TOOL:\s*\w+\]\s*\{[^}]+\}\s*\[/TOOL\]", "", response, flags=re.DOTALL)
        return cleaned.strip()

    def _execute_tool(self, name: str, args: dict[str, Any], context: ChatContext) -> Any:
        """Execute a tool and return the result."""
        graph = context.graph

        if name == "query_graph":
            query_str = args.get("query", "")
            from jarword_core.query import Query
            q = Query(graph)
            results = q.execute(query_str)
            return {
                "query": query_str,
                "nodes": [{"id": n.id, "label": n.label, "kind": n.kind.value} for n in results.nodes],
                "edges": [{"src": e.src, "dst": e.dst, "kind": e.kind.value} for e in results.edges],
                "count": len(results.nodes),
            }

        elif name == "get_node":
            node_id = args.get("node_id", "")
            node = next((n for n in graph.nodes if n.id == node_id), None)
            if not node:
                return {"error": f"Node {node_id} not found"}
            return {
                "id": node.id,
                "label": node.label,
                "kind": node.kind.value,
                "content": node.content,
                "confidence": node.confidence,
                "epistemic_state": node.epistemic_state.value,
                "provenance_count": len(node.provenance),
            }

        elif name == "get_graph_stats":
            view = GraphView(graph)
            kind_counts: dict[str, int] = {}
            for n in graph.nodes:
                kind_counts[n.kind.value] = kind_counts.get(n.kind.value, 0) + 1
            return {
                "total_nodes": graph.node_count(),
                "total_edges": graph.edge_count(),
                "kind_distribution": kind_counts,
                "is_dag": view.is_dag(),
            }

        elif name == "detect_contradictions":
            view = GraphView(graph)
            contradictions = view.detect_contradictions()
            return {
                "count": len(contradictions),
                "contradictions": [
                    {"node_a": c[0].label, "node_b": c[1].label}
                    for c in contradictions
                ],
            }

        elif name == "explain_node":
            node_id = args.get("node_id", "")
            from jarword_core.explanation import ExplanationEngine
            engine = ExplanationEngine()
            explanation = engine.explain(graph, node_id)
            return {
                "node_id": node_id,
                "evidence": [e.label for e in explanation.evidence],
                "reasoning_chain": explanation.reasoning_chain,
            }

        elif name == "search_web":
            # Web search requires external connectivity — return a placeholder
            # Real implementation would call a search API
            return {"note": "Web search requires configuration. Use the citation retrieval pipeline for academic search."}

        return {"error": f"Unknown tool: {name}"}


# ─── Convenience function ────────────────────────────────────────────────


def create_chat_controller(provider: ChatLLMProvider | None = None) -> ChatController:
    """Create a chat controller with the given provider."""
    return ChatController(provider=provider)
