"""wordis-core — the cognitive intermediate representation and runtime foundation.

This package provides:
- CogGraph IR (Pydantic models with provenance, confidence, versioning)
- SQLite persistence (GraphStore)
- NetworkX computational view (GraphView)
- GraphPatch system (TD-11: the only mutation path, with verification gates)
- Typed event bus (sync + async-ready)
- Project management
- Plugin protocol and registry

No server, no UI, no LLM. This is the deterministic substrate.
"""

from wordis_core.events import Event, EventBus, EventKind, PersistentEventBus, get_bus
from wordis_core.graph import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
    PatchRecord,
    Provenance,
    VerificationStatus,
)
from wordis_core.graph.patch import (
    PatchRejectedError,
    PatchValidation,
    apply_patch,
    diff_graphs,
    validate_patch,
)
from wordis_core.graph.store import GraphStore
from wordis_core.graph.view import GraphView
from wordis_core.plugins import Plugin, PluginRegistry, WidgetSpec, discover_plugins
from wordis_core.project import Project, create_project, open_project
from wordis_core.providers import (
    Contradiction,
    ContradictionProvider,
    EmbeddingProvider,
    ExtractionProvider,
    ProviderRegistry,
    ReasoningProvider,
    VerificationProvider,
    VerificationResult,
    get_registry,
)
from wordis_core.reasoning import ReasoningEngine, ReasoningResult
from wordis_core.belief import BeliefRevisionEngine, BeliefRevisionResult
from wordis_core.lessons import (
    FailureRecorder,
    FailureRecord,
    ImprovementTracker,
    Lesson,
    LessonStore,
)
from wordis_core.orchestrator import CognitiveCycleResult, CognitiveOrchestrator
from wordis_core.temporal import (
    DiffResult,
    GraphVersion,
    TemporalIndex,
    TemporalQuery,
    TimelineEntry,
    diff_graphs_temporal,
)
from wordis_core.explanation import (
    EvidenceItem,
    Explanation,
    ExplanationEngine,
    ReasoningStep,
)
from wordis_core.query import Query, QueryResult
from wordis_core.lesson_application import AdvisoryResult, LessonAdvisor, Recommendation

__version__ = "0.1.0"

__all__ = [
    # IR models
    "CogGraph", "Node", "Edge", "NodeKind", "EdgeKind", "EpistemicState", "Provenance",
    "ExtractionMeta", "GraphPatch", "PatchRecord", "VerificationStatus",
    # Patch system
    "apply_patch", "validate_patch", "diff_graphs", "PatchRejectedError", "PatchValidation",
    # Storage
    "GraphStore",
    # View
    "GraphView",
    # Events
    "Event", "EventBus", "EventKind", "PersistentEventBus", "get_bus",
    # Project
    "Project", "create_project", "open_project",
    # Plugins
    "Plugin", "PluginRegistry", "WidgetSpec", "discover_plugins",
    # Providers
    "ProviderRegistry", "get_registry",
    "ExtractionProvider", "ReasoningProvider", "EmbeddingProvider",
    "VerificationProvider", "ContradictionProvider",
    "VerificationResult", "Contradiction",
    # Reasoning
    "ReasoningEngine", "ReasoningResult",
    # Belief revision
    "BeliefRevisionEngine", "BeliefRevisionResult",
    # Self-improvement
    "Lesson", "LessonStore", "FailureRecorder", "FailureRecord", "ImprovementTracker",
    # Orchestrator
    "CognitiveOrchestrator", "CognitiveCycleResult",
    # Temporal
    "TemporalIndex", "TemporalQuery", "GraphVersion", "TimelineEntry", "DiffResult",
    "diff_graphs_temporal",
    # Explanation
    "Explanation", "ExplanationEngine", "EvidenceItem", "ReasoningStep",
    # Query
    "Query", "QueryResult",
    # Lesson application
    "LessonAdvisor", "AdvisoryResult", "Recommendation",
]
