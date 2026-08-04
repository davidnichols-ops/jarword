"""Typed event bus — in-process, sync-first, async-ready.

Events are ephemeral signals; SQLite is the durable state. Plugins and
agents subscribe via the bus to react without direct wiring. No Redis, no
Kafka — local-first means local-simple.

The bus is synchronous initially (handlers called inline on publish) but
the API is async-ready: handlers can be async and the bus will await them
when publish_async is called.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class EventKind(StrEnum):
    """All event types in the system."""

    # Document lifecycle
    document_created = "document.created"
    document_ingested = "document.ingested"
    document_parsed = "document.parsed"

    # Graph lifecycle
    graph_created = "graph.created"
    graph_extracted = "graph.extracted"
    graph_saved = "graph.saved"

    # Node/Edge lifecycle
    node_created = "node.created"
    node_updated = "node.updated"
    edge_created = "edge.created"

    # Patch lifecycle
    graph_patched = "graph.patched"
    patch_rejected = "patch.rejected"

    # System
    project_created = "project.created"
    visualization_requested = "visualization.requested"
    plugin_loaded = "plugin.loaded"
    widget_rendered = "widget.rendered"

    # Cognitive events (iteration 2)
    memory_created = "memory.created"
    memory_updated = "memory.updated"
    memory_superseded = "memory.superseded"
    contradiction_detected = "contradiction.detected"
    decision_made = "decision.made"
    evidence_added = "evidence.added"
    goal_changed = "goal.changed"
    failure_observed = "failure.observed"
    insight_generated = "insight.generated"
    belief_revised = "belief.revised"
    reasoning_completed = "reasoning.completed"


class Event(BaseModel):
    """A typed event published on the bus."""

    kind: EventKind
    payload: dict[str, Any] = Field(default_factory=dict)
    at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    correlation_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    caused_by: str | None = None  # correlation_id of the event that caused this one

    def __init__(self, kind: EventKind | str, **kwargs: Any) -> None:
        if isinstance(kind, str):
            kind = EventKind(kind)
        super().__init__(kind=kind, **kwargs)


SyncHandler = Callable[[Event], None]
AsyncHandler = Callable[[Event], Coroutine[Any, Any, None]]
Handler = SyncHandler | AsyncHandler


class EventBus:
    """In-process typed event bus.

    Usage:
        bus = EventBus()
        bus.subscribe(EventKind.node_created, lambda e: print(e))
        bus.publish(Event(kind=EventKind.node_created, payload={"id": "n_1"}))
    """

    def __init__(self) -> None:
        self._handlers: dict[EventKind, list[Handler]] = defaultdict(list)
        self._history: list[Event] = []
        self._max_history = 1000

    def subscribe(self, kind: EventKind, handler: Handler) -> None:
        self._handlers[kind].append(handler)

    def unsubscribe(self, kind: EventKind, handler: Handler) -> None:
        if handler in self._handlers[kind]:
            self._handlers[kind].remove(handler)

    def publish(self, event: Event) -> None:
        """Synchronously publish an event. Calls all handlers inline."""
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        for handler in self._handlers.get(event.kind, []):
            handler(event)

    async def publish_async(self, event: Event) -> None:
        """Publish an event, awaiting async handlers."""
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        for handler in self._handlers.get(event.kind, []):
            result = handler(event)
            if asyncio.iscoroutine(result):
                await result

    def history(self, kind: EventKind | None = None) -> list[Event]:
        if kind:
            return [e for e in self._history if e.kind == kind]
        return list(self._history)

    def clear_history(self) -> None:
        self._history.clear()


# Global default bus (convenience for CLI/simple scripts)
_default_bus: EventBus | None = None


def get_bus() -> EventBus:
    global _default_bus
    if _default_bus is None:
        _default_bus = EventBus()
    return _default_bus


class PersistentEventBus(EventBus):
    """An EventBus that persists every published event to a GraphStore.

    This gives us durable memory of what happened in the system.
    The graph can be reconstructed from the event log (event sourcing).
    """

    def __init__(self, store: Any) -> None:
        super().__init__()
        self._store = store
        self._project_id: str | None = None

    def set_project(self, project_id: str) -> None:
        self._project_id = project_id

    def publish(self, event: Event) -> None:
        """Publish and persist an event."""
        super().publish(event)
        try:
            self._store.save_event(event, project_id=self._project_id)
        except Exception:
            # Persistence failure should not break the bus
            pass

    async def publish_async(self, event: Event) -> None:
        """Publish and persist an event (async)."""
        await super().publish_async(event)
        try:
            self._store.save_event(event, project_id=self._project_id)
        except Exception:
            pass
