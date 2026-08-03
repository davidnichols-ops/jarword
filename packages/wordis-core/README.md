# wordis-core

The cognitive intermediate representation (CogGraph) and runtime foundation
for Wordis. Independently importable — gives you the IR, storage,
graph view, patch system, and event bus with no server, no UI, no LLM.

```python
from wordis_core.graph.models import CogGraph, Node, Edge, Provenance
from wordis_core.graph.store import GraphStore
from wordis_core.graph.view import GraphView
from wordis_core.graph.patch import apply_patch, GraphPatch
```
