"""Built-in cognitive widgets.

Each widget is a view over the CogGraph. They demonstrate the framework
without trying to build every possible visualization. New widgets are
added by implementing the Widget protocol and registering them.

Built-in widgets:
- DecisionWidget: extracts decision points, options, and tradeoffs
- TimelineWidget: orders events/nodes by dependencies (precedence)
- ArchitectureWidget: shows system components and their dependencies
- PuzzleWidget: extracts difficulty, domains, and reasoning paths
"""

from __future__ import annotations

from jarword_core.graph.models import CogGraph, EdgeKind, NodeKind

from jarword_widgets.registry import WidgetRegistry, WidgetResult


class DecisionWidget:
    """Extracts decision points, options, and tradeoffs from the graph."""

    name = "decision"
    display_name = "Decision Analysis"
    description = "Shows decision points, available options, and tradeoff relationships."
    node_kinds = [NodeKind.decision, NodeKind.tradeoff, NodeKind.risk]
    edge_kinds = [EdgeKind.alternative_to, EdgeKind.contradicts, EdgeKind.supports]

    def render(self, graph: CogGraph) -> WidgetResult:
        decisions = graph.nodes_by_kind(NodeKind.decision)
        tradeoffs = graph.nodes_by_kind(NodeKind.tradeoff)
        risks = graph.nodes_by_kind(NodeKind.risk)

        # Find alternatives (edges with alternative_to kind)
        alternatives = [e for e in graph.edges if e.kind == EdgeKind.alternative_to]
        contradictions = [e for e in graph.edges if e.kind == EdgeKind.contradicts]

        decision_items = []
        for d in decisions:
            options = [n.label for n in graph.neighbors(d.id)
                      if any(e.kind == EdgeKind.alternative_to for e in graph.edges_from(d.id))]
            decision_items.append({
                "decision": d.label,
                "confidence": d.confidence,
                "options": options,
                "provenance_count": len(d.provenance),
            })

        return WidgetResult(
            widget_name=self.name,
            render_type="list",
            title="Decision Analysis",
            description=f"{len(decisions)} decisions, {len(tradeoffs)} tradeoffs, {len(risks)} risks",
            data={
                "decisions": decision_items,
                "tradeoffs": [t.label for t in tradeoffs],
                "risks": [{"label": r.label, "confidence": r.confidence} for r in risks],
                "alternatives_count": len(alternatives),
                "contradictions_count": len(contradictions),
            },
        )


class TimelineWidget:
    """Orders nodes by dependency precedence — a causal timeline."""

    name = "timeline"
    display_name = "Causal Timeline"
    description = "Orders concepts by their dependency chain — what must happen first."
    node_kinds = list(NodeKind)  # consumes all kinds
    edge_kinds = [EdgeKind.depends_on, EdgeKind.precedes, EdgeKind.causes]

    def render(self, graph: CogGraph) -> WidgetResult:
        from jarword_core.graph.view import GraphView
        view = GraphView(graph)

        # Use topological sort if DAG, otherwise use precedence edges
        events = []
        if view.is_dag():
            try:
                order = view.topological_sort()
                for i, nid in enumerate(order):
                    node = graph.node_by_id(nid)
                    if node:
                        events.append({
                            "order": i,
                            "label": node.label,
                            "kind": node.kind.value,
                            "confidence": node.confidence,
                        })
            except ValueError:
                pass
        else:
            # Fallback: use precedes edges
            for node in graph.nodes:
                precedes_to = [e for e in graph.edges_from(node.id) if e.kind == EdgeKind.precedes]
                events.append({
                    "label": node.label,
                    "kind": node.kind.value,
                    "precedes": [graph.node_by_id(e.dst).label for e in precedes_to if graph.node_by_id(e.dst)],
                })

        return WidgetResult(
            widget_name=self.name,
            render_type="timeline",
            title="Causal Timeline",
            description=f"{len(events)} events ordered by dependency",
            data={"events": events, "is_dag": view.is_dag()},
        )


class ArchitectureWidget:
    """Shows system components and their dependencies."""

    name = "architecture"
    display_name = "Architecture View"
    description = "Shows system components, tools, and their dependency structure."
    node_kinds = [NodeKind.system, NodeKind.component, NodeKind.tool, NodeKind.method]
    edge_kinds = [EdgeKind.depends_on, EdgeKind.implements, EdgeKind.part_of]

    def render(self, graph: CogGraph) -> WidgetResult:
        systems = graph.nodes_by_kind(NodeKind.system)
        components = graph.nodes_by_kind(NodeKind.component)
        tools = graph.nodes_by_kind(NodeKind.tool)
        methods = graph.nodes_by_kind(NodeKind.method)

        # Build component hierarchy
        hierarchy = []
        for sys_node in systems:
            children = []
            for comp in components:
                # Check if component is part_of system
                is_part = any(
                    e.src == comp.id and e.dst == sys_node.id and e.kind == EdgeKind.part_of
                    for e in graph.edges
                )
                if is_part:
                    comp_tools = [
                        {"label": t.label, "confidence": t.confidence}
                        for t in tools
                        if any(e.src == t.id and e.dst == comp.id and e.kind == EdgeKind.depends_on
                               for e in graph.edges)
                    ]
                    children.append({
                        "component": comp.label,
                        "tools": comp_tools,
                    })
            hierarchy.append({
                "system": sys_node.label,
                "components": children,
            })

        # Find bottlenecks (high in-degree nodes)
        from jarword_core.graph.view import GraphView
        view = GraphView(graph)
        centrality = view.centrality()
        bottlenecks = sorted(
            [(graph.node_by_id(nid).label, c) for nid, c in centrality.items() if c > 0.3 and graph.node_by_id(nid)],
            key=lambda x: x[1], reverse=True
        )[:5]

        return WidgetResult(
            widget_name=self.name,
            render_type="tree",
            title="Architecture View",
            description=f"{len(systems)} systems, {len(components)} components, {len(tools)} tools",
            data={
                "hierarchy": hierarchy,
                "bottlenecks": [{"label": b[0], "centrality": round(b[1], 3)} for b in bottlenecks],
                "method_count": len(methods),
            },
        )


class PuzzleWidget:
    """Extracts difficulty, domains, and reasoning paths from the graph."""

    name = "puzzle"
    display_name = "Puzzle Analysis"
    description = "Analyzes the cognitive structure — difficulty, domains, reasoning paths."
    node_kinds = list(NodeKind)
    edge_kinds = list(EdgeKind)

    def render(self, graph: CogGraph) -> WidgetResult:
        from jarword_core.graph.view import GraphView
        view = GraphView(graph)
        stats = view.stats()

        # Determine domains from topic/concept nodes
        domains = [n.label for n in graph.nodes_by_kind(NodeKind.topic)]
        if not domains:
            domains = [n.label for n in graph.nodes_by_kind(NodeKind.concept)][:5]

        # Find questions and assumptions
        questions = [n.label for n in graph.nodes_by_kind(NodeKind.question)]
        assumptions = [n.label for n in graph.nodes_by_kind(NodeKind.assumption)]

        # Find claims and evidence
        claims = graph.nodes_by_kind(NodeKind.claim)
        evidence = graph.nodes_by_kind(NodeKind.evidence)

        # Reasoning paths: longest paths in the DAG
        reasoning_paths = []
        if view.is_dag():
            try:
                # Find longest path
                import networkx as nx
                dag = view.nx
                if dag.number_of_nodes() > 0:
                    longest = nx.dag_longest_path(dag)
                    path_labels = [graph.node_by_id(nid).label for nid in longest if graph.node_by_id(nid)]
                    reasoning_paths.append({
                        "length": len(longest),
                        "path": path_labels,
                    })
            except Exception:
                pass

        # Difficulty heuristic: based on graph complexity
        complexity = stats["node_count"] + stats["edge_count"] * 2
        if complexity < 10:
            difficulty = "beginner"
        elif complexity < 30:
            difficulty = "intermediate"
        elif complexity < 60:
            difficulty = "advanced"
        else:
            difficulty = "expert"

        return WidgetResult(
            widget_name=self.name,
            render_type="custom",
            title="Puzzle Analysis",
            description=f"Difficulty: {difficulty}, {len(domains)} domains",
            data={
                "difficulty": difficulty,
                "complexity_score": complexity,
                "domains": domains,
                "questions": questions,
                "assumptions": assumptions,
                "claims_count": len(claims),
                "evidence_count": len(evidence),
                "reasoning_paths": reasoning_paths,
                "graph_stats": stats,
            },
        )


def default_registry() -> WidgetRegistry:
    """Create a registry with all built-in widgets registered."""
    registry = WidgetRegistry()
    registry.register(DecisionWidget())
    registry.register(TimelineWidget())
    registry.register(ArchitectureWidget())
    registry.register(PuzzleWidget())
    return registry
