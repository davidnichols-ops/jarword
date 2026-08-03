"""CogGraph IR — the cognitive intermediate representation.

This is the single source of truth for "what a document means" inside
Jarvis Word. The product is the provenance-bearing transformation pipeline
(raw → structured cognition → action surface). The CogGraph is the current
representation of "structured cognition" — it is a typed graph where every
node and edge carries provenance (source text span), confidence, and model
attribution.

Design principles:
- Serializable: JSON + SQLite. No in-memory-only objects cross boundaries.
- Provenance-bearing: every node/edge records the exact source span.
- Editable: human edits are tracked separately from extractions.
- Versioned: CogGraphs are immutable snapshots; edits produce new versions.
- Model-attributed: each extraction records which model + prompt produced it.
- Confidence-scored: never present auto-extraction as ground truth.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _uid(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


# ─── Enums ──────────────────────────────────────────────────────────────


class NodeKind(str, Enum):
    """The kind of cognitive object a node represents."""

    concept = "concept"
    claim = "claim"
    entity = "entity"
    system = "system"
    component = "component"
    metric = "metric"
    method = "method"
    tool = "tool"
    risk = "risk"
    decision = "decision"
    question = "question"
    evidence = "evidence"
    assumption = "assumption"
    tradeoff = "tradeoff"
    topic = "topic"
    other = "other"


class EdgeKind(str, Enum):
    """The type of relationship between two cognitive objects."""

    depends_on = "depends_on"
    implements = "implements"
    causes = "causes"
    requires = "requires"
    contradicts = "contradicts"
    supports = "supports"
    relates_to = "relates_to"
    part_of = "part_of"
    derives_from = "derives_from"
    produces = "produces"
    enables = "enables"
    hinders = "hinders"
    alternative_to = "alternative_to"
    precedes = "precedes"
    evaluates = "evaluates"
    answers = "answers"
    assumes = "assumes"


class VerificationStatus(str, Enum):
    """Status of a GraphPatch's verification claim."""

    pending = "pending"
    verified = "verified"
    rejected = "rejected"
    auto = "auto"  # runtime-verified (provenance present, schema valid)


class EpistemicState(str, Enum):
    """The epistemic status of a node — what kind of belief is this?

    This is the foundation of memory quality. Without distinguishing
    observed facts from inferences from hypotheses, the system cannot:
    - detect contradictions (two facts can't contradict; two hypotheses can)
    - revise beliefs (superseding requires knowing what was believed)
    - reason about uncertainty (inferences need different treatment than observations)
    - learn from failure (retracted beliefs are training signals)
    """

    observed = "observed"          # directly extracted from source text
    inferred = "inferred"          # derived by reasoning over observed facts
    hypothesized = "hypothesized"  # proposed but not yet verified
    superseded = "superseded"      # replaced by a newer belief
    retracted = "retracted"        # withdrawn due to error or contradiction


# ─── Provenance ──────────────────────────────────────────────────────────


class Provenance(BaseModel):
    """A source span that produced or supports a node or edge.

    Provenance is the thread that runs through the entire pipeline. Without
    it, extraction is unverifiable and edits are meaningless. A node or edge
    may have multiple provenance entries (supported by multiple spans).
    """

    document_id: str
    chunk_id: str
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)
    snippet: str = Field(description="The exact text span, stored for fast UI highlight")

    @field_validator("char_end")
    @classmethod
    def _end_after_start(cls, v: int, info) -> int:
        start = info.data.get("char_start", 0)
        if v < start:
            raise ValueError(f"char_end ({v}) must be >= char_start ({start})")
        return v


# ─── Extraction Metadata ────────────────────────────────────────────────


class ExtractionMeta(BaseModel):
    """Records how a CogGraph was produced — for audit and comparison."""

    model: str = "deterministic"  # "ollama:llama3.1:8b", "mlx:qwen2.5-7b", etc.
    prompt_id: str = "builtin:v1"  # versioned prompt fingerprint
    extracted_at: str = Field(default_factory=_utcnow)
    provider: str = "deterministic"  # "ollama" | "mlx" | "openai-compat" | "deterministic"
    method: str = "manual"  # "manual" | "deterministic" | "llm"


# ─── Node ────────────────────────────────────────────────────────────────


class Node(BaseModel):
    """A cognitive object in the graph.

    Nodes represent concepts, claims, entities, systems, metrics, etc.
    Every node carries provenance (where it came from) and confidence
    (how sure we are). Attributes hold widget-specific payload.

    Epistemic fields (added in evolution iteration 1):
    - epistemic_state: what kind of belief is this?
    - valid_from: when did this belief become active?
    - valid_until: when was this belief superseded/retracted? (None = still active)
    - superseded_by: which node replaced this one? (None if not superseded)
    """

    id: str = Field(default_factory=lambda: _uid("n_"))
    label: str
    kind: NodeKind = NodeKind.concept
    content: str = ""  # longer description / the claim text
    provenance: list[Provenance] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=_utcnow)
    updated_at: str = Field(default_factory=_utcnow)
    # Epistemic fields
    epistemic_state: EpistemicState = EpistemicState.observed
    valid_from: str | None = None  # when this belief became active
    valid_until: str | None = None  # when superseded/retracted (None = active)
    superseded_by: str | None = None  # node id that replaced this one

    def add_provenance(self, p: Provenance) -> None:
        # O(1) deduplication using a frozenset key
        key = (p.document_id, p.chunk_id, p.char_start, p.char_end)
        if not hasattr(self, "_prov_keys"):
            object.__setattr__(self, "_prov_keys", set())
        if key not in self._prov_keys:
            self._prov_keys.add(key)
            self.provenance.append(p)
            self.updated_at = _utcnow()

    @property
    def is_active(self) -> bool:
        """Is this belief currently active (not superseded or retracted)?"""
        return self.epistemic_state in (EpistemicState.observed, EpistemicState.inferred, EpistemicState.hypothesized)

    @property
    def is_certain(self) -> bool:
        """Is this an observed fact (not an inference or hypothesis)?"""
        return self.epistemic_state == EpistemicState.observed


# ─── Edge ────────────────────────────────────────────────────────────────


class Edge(BaseModel):
    """A typed relationship between two cognitive objects.

    Like nodes, edges carry provenance and confidence. An edge without
    provenance is an assertion, not a finding.
    """

    id: str = Field(default_factory=lambda: _uid("e_"))
    src: str = Field(description="Source node id")
    dst: str = Field(description="Target node id")
    kind: EdgeKind = EdgeKind.relates_to
    provenance: list[Provenance] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=_utcnow)
    updated_at: str = Field(default_factory=_utcnow)

    def add_provenance(self, p: Provenance) -> None:
        # O(1) deduplication using a frozenset key
        key = (p.document_id, p.chunk_id, p.char_start, p.char_end)
        if not hasattr(self, "_prov_keys"):
            object.__setattr__(self, "_prov_keys", set())
        if key not in self._prov_keys:
            self._prov_keys.add(key)
            self.provenance.append(p)
            self.updated_at = _utcnow()


# ─── CogGraph ────────────────────────────────────────────────────────────


class CogGraph(BaseModel):
    """A versioned snapshot of cognitive understanding.

    CogGraphs are immutable. Mutations produce new versions via GraphPatch.
    The parent_id chain gives us undo, diff, and audit.
    """

    id: str = Field(default_factory=lambda: _uid("g_"))
    project_id: str
    document_ids: list[str] = Field(default_factory=list)
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    meta: ExtractionMeta = Field(default_factory=ExtractionMeta)
    parent_id: str | None = None
    created_at: str = Field(default_factory=_utcnow)

    def node_by_id(self, node_id: str) -> Node | None:
        for n in self.nodes:
            if n.id == node_id:
                return n
        return None

    def edge_by_id(self, edge_id: str) -> Edge | None:
        for e in self.edges:
            if e.id == edge_id:
                return e
        return None

    def nodes_by_label(self, label: str) -> list[Node]:
        return [n for n in self.nodes if n.label.lower() == label.lower()]

    def nodes_by_kind(self, kind: NodeKind) -> list[Node]:
        return [n for n in self.nodes if n.kind == kind]

    def edges_from(self, node_id: str) -> list[Edge]:
        return [e for e in self.edges if e.src == node_id]

    def edges_to(self, node_id: str) -> list[Edge]:
        return [e for e in self.edges if e.dst == node_id]

    def neighbors(self, node_id: str) -> list[Node]:
        """All nodes connected to node_id (either direction)."""
        neighbor_ids = set()
        for e in self.edges:
            if e.src == node_id:
                neighbor_ids.add(e.dst)
            elif e.dst == node_id:
                neighbor_ids.add(e.src)
        return [n for n in self.nodes if n.id in neighbor_ids]

    def node_count(self) -> int:
        return len(self.nodes)

    def edge_count(self) -> int:
        return len(self.edges)

    def has_node(self, node_id: str) -> bool:
        return any(n.id == node_id for n in self.nodes)

    def has_edge(self, edge_id: str) -> bool:
        return any(e.id == edge_id for e in self.edges)


# ─── GraphPatch (TD-11) ─────────────────────────────────────────────────


class GraphPatch(BaseModel):
    """A proposed state transition for a CogGraph.

    This is the ONLY mutation path (TD-11). Agents and humans both emit
    patches. The runtime rejects patches that:
    - lack a non-empty reason
    - lack a non-empty intent
    - lack verification
    - add nodes/edges without provenance

    Applying a patch produces a new CogGraph (parent_id = base_id).
    This gives us undo, diff, audit, and agent safety in one mechanism.
    """

    base_id: str = Field(description="CogGraph id this patch applies to")
    author: str = Field(description="Agent id or 'user'")
    intent: str = Field(description="WHAT the author intended", min_length=1)
    reason: str = Field(description="WHY this change is being made", min_length=1)
    verification: str = Field(
        default="",
        description="How the author verified this is sound. Empty = runtime will reject.",
    )
    add_nodes: list[Node] = Field(default_factory=list)
    add_edges: list[Edge] = Field(default_factory=list)
    remove_node_ids: list[str] = Field(default_factory=list)
    remove_edge_ids: list[str] = Field(default_factory=list)
    update_nodes: list[Node] = Field(default_factory=list)
    created_at: str = Field(default_factory=_utcnow)
    patch_id: str = Field(default_factory=lambda: _uid("p_"))
    verification_status: VerificationStatus = VerificationStatus.pending

    def is_empty(self) -> bool:
        return not (
            self.add_nodes
            or self.add_edges
            or self.remove_node_ids
            or self.remove_edge_ids
            or self.update_nodes
        )

    def summary(self) -> str:
        return (
            f"patch[{self.patch_id}] by {self.author}: "
            f"+{len(self.add_nodes)}N +{len(self.add_edges)}E "
            f"-{len(self.remove_node_ids)}N -{len(self.remove_edge_ids)}E "
            f"~{len(self.update_nodes)}N"
        )


# ─── PatchRecord (audit trail) ──────────────────────────────────────────


class PatchRecord(BaseModel):
    """An applied patch in the audit history."""

    patch: GraphPatch
    applied_at: str = Field(default_factory=_utcnow)
    resulting_graph_id: str
    accepted: bool = True
    rejection_reason: str = ""
