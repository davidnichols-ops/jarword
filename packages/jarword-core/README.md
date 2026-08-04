# jarword-core

The cognitive intermediate representation (CogGraph) and runtime foundation
for Jarword. Independently importable — gives you the IR, storage,
graph view, patch system, and event bus with no server, no UI, no LLM.

```python
from jarword_core.graph.models import CogGraph, Node, Edge, Provenance
from jarword_core.graph.store import GraphStore
from jarword_core.graph.view import GraphView
from jarword_core.graph.patch import apply_patch, GraphPatch
```
