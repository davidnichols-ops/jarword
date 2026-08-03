"""Tests for event persistence and causal chain tracking.

Iteration 2 — durable memory of what happened in the system.
"""

import pytest
from jarvis_core.events import Event, EventBus, EventKind, PersistentEventBus
from jarvis_core.graph.store import GraphStore


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "test.db")
    s.create_project("p1", "Test", "/tmp")
    yield s
    s.close()


class TestEventPersistence:
    def test_save_and_load_event(self, store):
        event = Event(
            kind=EventKind.memory_created,
            payload={"node_id": "n1", "label": "test"},
        )
        row_id = store.save_event(event, project_id="p1")
        assert row_id > 0

        events = store.load_events()
        assert len(events) == 1
        assert events[0]["kind"] == "memory.created"
        assert events[0]["payload"]["node_id"] == "n1"
        assert events[0]["project_id"] == "p1"

    def test_load_events_filtered_by_kind(self, store):
        store.save_event(Event(kind=EventKind.memory_created, payload={}), project_id="p1")
        store.save_event(Event(kind=EventKind.contradiction_detected, payload={}), project_id="p1")
        store.save_event(Event(kind=EventKind.memory_created, payload={}), project_id="p1")

        memory_events = store.load_events(kind="memory.created")
        assert len(memory_events) == 2
        contra_events = store.load_events(kind="contradiction.detected")
        assert len(contra_events) == 1

    def test_event_count(self, store):
        assert store.event_count() == 0
        store.save_event(Event(kind=EventKind.node_created, payload={}), project_id="p1")
        store.save_event(Event(kind=EventKind.edge_created, payload={}), project_id="p1")
        assert store.event_count() == 2
        assert store.event_count("node.created") == 1

    def test_causal_chain(self, store):
        """Test that caused_by links create a traceable causal chain."""
        root = Event(kind=EventKind.document_ingested, payload={"doc": "d1"})
        store.save_event(root, project_id="p1")

        # Event caused by root
        child = Event(
            kind=EventKind.graph_extracted,
            payload={"graph": "g1"},
            caused_by=root.correlation_id,
        )
        store.save_event(child, project_id="p1")

        # Event caused by child
        grandchild = Event(
            kind=EventKind.memory_created,
            payload={"node": "n1"},
            caused_by=child.correlation_id,
        )
        store.save_event(grandchild, project_id="p1")

        chain = store.event_chain(grandchild.correlation_id)
        assert len(chain) == 3
        assert chain[0]["kind"] == "document.ingested"  # root
        assert chain[1]["kind"] == "graph.extracted"    # child
        assert chain[2]["kind"] == "memory.created"     # grandchild

    def test_causal_chain_circular_safe(self, store):
        """Circular caused_by references should not infinite loop."""
        e1 = Event(kind=EventKind.node_created, payload={})
        e2 = Event(kind=EventKind.node_updated, payload={}, caused_by=e1.correlation_id)
        # Make e1 caused by e2 (circular)
        e1_circular = Event(
            kind=EventKind.node_created,
            payload={},
            correlation_id=e1.correlation_id,
            caused_by=e2.correlation_id,
        )
        store.save_event(e1_circular, project_id="p1")
        store.save_event(e2, project_id="p1")

        chain = store.event_chain(e1.correlation_id)
        # Should be bounded, not infinite
        assert len(chain) <= 2

    def test_load_events_chronological_order(self, store):
        """Events should be returned in chronological order."""
        for i in range(5):
            store.save_event(
                Event(kind=EventKind.node_created, payload={"index": i}),
                project_id="p1",
            )

        events = store.load_events()
        indices = [e["payload"]["index"] for e in events]
        assert indices == [0, 1, 2, 3, 4]  # chronological

    def test_load_events_with_limit_and_offset(self, store):
        for i in range(10):
            store.save_event(
                Event(kind=EventKind.node_created, payload={"index": i}),
                project_id="p1",
            )

        page1 = store.load_events(limit=3, offset=0)
        page2 = store.load_events(limit=3, offset=3)
        assert len(page1) == 3
        assert len(page2) == 3
        assert page1[-1]["payload"]["index"] == 2
        assert page2[-1]["payload"]["index"] == 5


class TestPersistentEventBus:
    def test_persistent_bus_saves_events(self, store):
        bus = PersistentEventBus(store)
        bus.set_project("p1")

        bus.publish(Event(kind=EventKind.memory_created, payload={"node": "n1"}))
        bus.publish(Event(kind=EventKind.contradiction_detected, payload={"a": "n1", "b": "n2"}))

        assert store.event_count() == 2
        events = store.load_events()
        assert len(events) == 2
        assert events[0]["kind"] == "memory.created"
        assert events[1]["kind"] == "contradiction.detected"

    def test_persistent_bus_preserves_in_memory_history(self, store):
        bus = PersistentEventBus(store)
        bus.publish(Event(kind=EventKind.node_created, payload={"id": "n1"}))

        # In-memory history should also work
        assert len(bus.history()) == 1

    def test_persistent_bus_survives_restart(self, store):
        """Events persisted to SQLite survive bus recreation."""
        bus1 = PersistentEventBus(store)
        bus1.set_project("p1")
        bus1.publish(Event(kind=EventKind.memory_created, payload={"node": "n1"}))
        bus1.publish(Event(kind=EventKind.decision_made, payload={"decision": "d1"}))

        # Simulate restart: create a new bus
        bus2 = PersistentEventBus(store)
        bus2.set_project("p1")

        # The events are still in the store
        assert store.event_count() == 2
        events = store.load_events()
        assert len(events) == 2

    def test_persistent_bus_subscribers_still_work(self, store):
        bus = PersistentEventBus(store)
        received = []
        bus.subscribe(EventKind.memory_created, lambda e: received.append(e))

        bus.publish(Event(kind=EventKind.memory_created, payload={"x": 1}))

        assert len(received) == 1
        assert received[0].payload["x"] == 1
        assert store.event_count() == 1  # also persisted

    def test_persistent_bus_caused_by_tracking(self, store):
        """Events published with caused_by should persist the causal link."""
        bus = PersistentEventBus(store)
        bus.set_project("p1")

        root = Event(kind=EventKind.document_ingested, payload={"doc": "d1"})
        bus.publish(root)

        child = Event(
            kind=EventKind.graph_extracted,
            payload={"graph": "g1"},
            caused_by=root.correlation_id,
        )
        bus.publish(child)

        chain = store.event_chain(child.correlation_id)
        assert len(chain) == 2
        assert chain[0]["kind"] == "document.ingested"
        assert chain[1]["kind"] == "graph.extracted"


class TestCognitiveEventKinds:
    def test_all_cognitive_kinds_exist(self):
        """Verify all cognitive event kinds from the directive exist."""
        assert EventKind.memory_created
        assert EventKind.memory_updated
        assert EventKind.memory_superseded
        assert EventKind.contradiction_detected
        assert EventKind.decision_made
        assert EventKind.evidence_added
        assert EventKind.goal_changed
        assert EventKind.failure_observed
        assert EventKind.insight_generated
        assert EventKind.belief_revised
        assert EventKind.reasoning_completed

    def test_cognitive_event_values_are_dotted(self):
        """Event kind values should use dotted notation."""
        assert EventKind.memory_created.value == "memory.created"
        assert EventKind.contradiction_detected.value == "contradiction.detected"
        assert EventKind.failure_observed.value == "failure.observed"
