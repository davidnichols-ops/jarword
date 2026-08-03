# jarvis-core

The cognitive intermediate representation (CogGraph) and runtime foundation
for Jarvis Word. Independently importable — gives you the IR, storage,
graph view, patch system, and event bus with no server, no UI, no LLM.

```python
from jarvis_core.graph.models import CogGraph, Node, Edge, Provenance
from jarvis_core.graph.store import GraphStore
from jarvis_core.graph.view import GraphView
from jarvis_core.graph.patch import apply_patch, GraphPatch
```
