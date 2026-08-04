"""Tests for the event bus."""

import asyncio

from jarword_core.events import Event, EventBus, EventKind


class TestEventBus:
    def test_subscribe_and_publish(self):
        bus = EventBus()
        received = []
        bus.subscribe(EventKind.node_created, lambda e: received.append(e))
        bus.publish(Event(kind=EventKind.node_created, payload={"id": "n_1"}))
        assert len(received) == 1
        assert received[0].payload["id"] == "n_1"

    def test_multiple_handlers(self):
        bus = EventBus()
        results = []
        bus.subscribe(EventKind.node_created, lambda e: results.append("a"))
        bus.subscribe(EventKind.node_created, lambda e: results.append("b"))
        bus.publish(Event(kind=EventKind.node_created))
        assert results == ["a", "b"]

    def test_unsubscribe(self):
        bus = EventBus()
        received = []
        def handler(e):
            return received.append(e)
        bus.subscribe(EventKind.node_created, handler)
        bus.unsubscribe(EventKind.node_created, handler)
        bus.publish(Event(kind=EventKind.node_created))
        assert len(received) == 0

    def test_no_handler_for_kind(self):
        bus = EventBus()
        # Should not raise
        bus.publish(Event(kind=EventKind.edge_created))

    def test_history(self):
        bus = EventBus()
        bus.publish(Event(kind=EventKind.node_created, payload={"i": 1}))
        bus.publish(Event(kind=EventKind.edge_created, payload={"i": 2}))
        assert len(bus.history()) == 2
        assert len(bus.history(EventKind.node_created)) == 1

    def test_clear_history(self):
        bus = EventBus()
        bus.publish(Event(kind=EventKind.node_created))
        bus.clear_history()
        assert len(bus.history()) == 0

    def test_event_from_string_kind(self):
        e = Event(kind="node.created", payload={"x": 1})
        assert e.kind == EventKind.node_created

    def test_correlation_id_auto(self):
        e1 = Event(kind=EventKind.node_created)
        e2 = Event(kind=EventKind.node_created)
        assert e1.correlation_id != e2.correlation_id

    def test_async_handler(self):
        bus = EventBus()
        received = []

        async def handler(e):
            received.append(e.payload["val"])

        bus.subscribe(EventKind.node_created, handler)
        asyncio.run(bus.publish_async(Event(kind=EventKind.node_created, payload={"val": 42})))
        assert received == [42]

    def test_history_max_size(self):
        bus = EventBus()
        bus._max_history = 5
        for i in range(10):
            bus.publish(Event(kind=EventKind.node_created, payload={"i": i}))
        assert len(bus.history()) == 5
        assert bus.history()[0].payload["i"] == 5  # oldest kept is index 5
