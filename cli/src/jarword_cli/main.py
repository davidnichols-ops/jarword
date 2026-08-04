"""Jarword CLI — command-line interface to the cognitive pipeline.

Commands:
    jarword init <path>          Create a new project
    jarword ingest <path> <file> Ingest a document into a project
    jarword graph <path>         Show the head graph summary
    jarword query <path> <q>     Query the head graph
    jarword export <path> <file> Export the head graph as JSON
    jarword nodes <path>         List nodes in the head graph
    jarword patches <path>       List patch history
    jarword serve <path>         Start the local server
    jarword info <path>          Show project info
    jarword think <path>         Run a cognitive cycle
    jarword explain <path> <id>  Explain why a node exists
    jarword timeline <path>      Show temporal timeline
    jarword diff <path> <g1> <g2>  Diff two graphs
"""

from __future__ import annotations

from pathlib import Path

import typer
from jarword_core.graph.models import NodeKind
from jarword_core.graph.view import GraphView
from jarword_core.project import create_project, open_project
from jarword_ingest.pipeline import ingest_file
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

app = typer.Typer(
    name="jarword",
    help="Jarword — a local-first cognitive computing environment.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def init(
    path: str = typer.Argument(..., help="Path for the new project"),
    name: str = typer.Option(None, "--name", "-n", help="Project name (defaults to dir name)"),
):
    """Create a new Jarword project."""
    project = create_project(path, name)
    console.print(Panel(
        f"[green]Project created[/green]\n\n"
        f"  ID:   {project.id}\n"
        f"  Name: {project.name}\n"
        f"  Path: {project.path}",
        title="Jarword Project",
    ))


@app.command()
def ingest(
    path: str = typer.Argument(..., help="Path to the project"),
    file: str = typer.Argument(..., help="File to ingest (.txt, .md, .json)"),
):
    """Ingest a document into a project."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    file_path = Path(file)
    if not file_path.exists():
        console.print(f"[red]Error:[/red] File not found: {file}")
        raise typer.Exit(1)

    console.print(f"[dim]Ingesting {file_path.name}...[/dim]")
    doc, graph = ingest_file(file_path, project)

    table = Table(title="Ingestion Results")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Document ID", doc.id)
    table.add_row("Filename", doc.filename)
    table.add_row("Format", doc.format.value)
    table.add_row("Chunks", str(doc.chunk_count))
    table.add_row("Characters", str(doc.char_count))
    table.add_row("Graph ID", graph.id)
    table.add_row("Nodes", str(graph.node_count()))
    table.add_row("Edges", str(graph.edge_count()))
    console.print(table)


@app.command()
def graph(
    path: str = typer.Argument(..., help="Path to the project"),
    detail: bool = typer.Option(False, "--detail", "-d", help="Show all nodes and edges"),
):
    """Show the head graph summary."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        g = store.load_head_graph(project.id)
        if not g:
            console.print("[yellow]No graph found. Ingest a document first.[/yellow]")
            raise typer.Exit(0)

        view = GraphView(g)
        stats = view.stats()

        table = Table(title=f"Graph: {g.id}")
        table.add_column("Property", style="cyan")
        table.add_column("Value", style="green")
        table.add_row("Graph ID", g.id)
        table.add_row("Parent", g.parent_id or "(root)")
        table.add_row("Nodes", str(stats["node_count"]))
        table.add_row("Edges", str(stats["edge_count"]))
        table.add_row("Is DAG", str(stats["is_dag"]))
        table.add_row("Components", str(stats["components"]))
        table.add_row("Density", f"{stats['density']:.4f}")
        table.add_row("Model", g.meta.model)
        console.print(table)

        if detail:
            console.print("\n[bold]Nodes:[/bold]")
            node_table = Table()
            node_table.add_column("ID", style="dim")
            node_table.add_column("Label", style="cyan")
            node_table.add_column("Kind", style="yellow")
            node_table.add_column("Confidence", style="green")
            node_table.add_column("Provenance", style="dim")
            for node in g.nodes:
                node_table.add_row(
                    node.id,
                    node.label,
                    node.kind.value,
                    f"{node.confidence:.2f}",
                    str(len(node.provenance)),
                )
            console.print(node_table)

            console.print("\n[bold]Edges:[/bold]")
            edge_table = Table()
            edge_table.add_column("ID", style="dim")
            edge_table.add_column("Source", style="cyan")
            edge_table.add_column("Target", style="cyan")
            edge_table.add_column("Kind", style="yellow")
            edge_table.add_column("Confidence", style="green")
            for edge in g.edges:
                src = g.node_by_id(edge.src)
                dst = g.node_by_id(edge.dst)
                edge_table.add_row(
                    edge.id,
                    src.label if src else edge.src,
                    dst.label if dst else edge.dst,
                    edge.kind.value,
                    f"{edge.confidence:.2f}",
                )
            console.print(edge_table)


@app.command()
def query(
    path: str = typer.Argument(..., help="Path to the project"),
    q: str = typer.Argument(..., help="Query string (e.g. 'search:YOLO11', 'kind:tool', 'depends_on:X')"),
):
    """Query the head graph."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        g = store.load_head_graph(project.id)
        if not g:
            console.print("[yellow]No graph found.[/yellow]")
            raise typer.Exit(1)

        view = GraphView(g)

        if q.startswith("depends_on:"):
            label = q[len("depends_on:"):]
            nodes = g.nodes_by_label(label)
            if not nodes:
                console.print(f"[yellow]No node found with label '{label}'[/yellow]")
                raise typer.Exit(0)
            results = view.what_depends_on(nodes[0].id)
            console.print(f"[bold]What depends on {label}:[/bold]")
            for n in results:
                if n:
                    console.print(f"  {n.label} ({n.kind.value}, conf={n.confidence:.2f})")

        elif q.startswith("dependencies:"):
            label = q[len("dependencies:"):]
            nodes = g.nodes_by_label(label)
            if not nodes:
                console.print(f"[yellow]No node found with label '{label}'[/yellow]")
                raise typer.Exit(0)
            results = view.depends_on(nodes[0].id)
            console.print(f"[bold]Dependencies of {label}:[/bold]")
            for n in results:
                if n:
                    console.print(f"  {n.label} ({n.kind.value}, conf={n.confidence:.2f})")

        elif q.startswith("kind:"):
            kind_str = q[len("kind:"):]
            try:
                kind = NodeKind(kind_str)
            except ValueError:
                console.print(f"[red]Error:[/red] Unknown kind: {kind_str}")
                raise typer.Exit(1)
            nodes = g.nodes_by_kind(kind)
            console.print(f"[bold]Nodes of kind '{kind_str}':[/bold]")
            for n in nodes:
                console.print(f"  {n.label} (conf={n.confidence:.2f})")

        elif q.startswith("search:"):
            term = q[len("search:"):]
            results = store.search_nodes(term)
            console.print(f"[bold]Search results for '{term}':[/bold]")
            for r in results:
                console.print(f"  {r['label']} — {r['content'][:60]}")

        elif q.startswith("path:"):
            parts = q[len("path:"):].split("->")
            if len(parts) != 2:
                console.print("[red]Error:[/red] Format: path:X->Y")
                raise typer.Exit(1)
            src_nodes = g.nodes_by_label(parts[0].strip())
            dst_nodes = g.nodes_by_label(parts[1].strip())
            if not src_nodes or not dst_nodes:
                console.print("[yellow]Source or destination node not found[/yellow]")
                raise typer.Exit(0)
            path_nodes = view.shortest_path(src_nodes[0].id, dst_nodes[0].id)
            if not path_nodes:
                console.print("[yellow]No path found[/yellow]")
                raise typer.Exit(0)
            console.print("[bold]Shortest path:[/bold]")
            for nid in path_nodes:
                n = g.node_by_id(nid)
                console.print(f"  {n.label if n else nid}")

        else:
            results = store.search_nodes(q)
            console.print(f"[bold]Search results for '{q}':[/bold]")
            for r in results:
                console.print(f"  {r['label']} — {r['content'][:60]}")


@app.command()
def export(
    path: str = typer.Argument(..., help="Path to the project"),
    output: str = typer.Argument(..., help="Output file path (.json)"),
):
    """Export the head graph as JSON."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        g = store.load_head_graph(project.id)
        if not g:
            console.print("[yellow]No graph found.[/yellow]")
            raise typer.Exit(1)

        output_path = Path(output)
        output_path.write_text(g.model_dump_json(indent=2))
        console.print(f"[green]Exported graph to {output_path}[/green]")
        console.print(f"  Nodes: {g.node_count()}, Edges: {g.edge_count()}")


@app.command()
def nodes(
    path: str = typer.Argument(..., help="Path to the project"),
    kind: str = typer.Option(None, "--kind", "-k", help="Filter by node kind"),
):
    """List nodes in the head graph."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        g = store.load_head_graph(project.id)
        if not g:
            console.print("[yellow]No graph found.[/yellow]")
            raise typer.Exit(1)

        nodes = g.nodes
        if kind:
            try:
                k = NodeKind(kind)
                nodes = g.nodes_by_kind(k)
            except ValueError:
                console.print(f"[red]Error:[/red] Unknown kind: {kind}")
                raise typer.Exit(1)

        table = Table(title=f"Nodes ({len(nodes)})")
        table.add_column("Label", style="cyan")
        table.add_column("Kind", style="yellow")
        table.add_column("Confidence", style="green")
        table.add_column("Provenance", style="dim")
        for n in nodes:
            table.add_row(n.label, n.kind.value, f"{n.confidence:.2f}", str(len(n.provenance)))
        console.print(table)


@app.command()
def patches(
    path: str = typer.Argument(..., help="Path to the project"),
):
    """List patch history."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        records = store.list_patches(project.id)
        if not records:
            console.print("[yellow]No patches recorded.[/yellow]")
            raise typer.Exit(0)

        table = Table(title=f"Patch History ({len(records)})")
        table.add_column("Patch ID", style="dim")
        table.add_column("Author", style="cyan")
        table.add_column("Intent", style="yellow")
        table.add_column("Accepted", style="green")
        table.add_column("Applied At", style="dim")
        for r in records:
            table.add_row(
                r["patch_id"],
                r["author"],
                r["intent"][:40],
                "✓" if r["accepted"] else "✗",
                r["applied_at"],
            )
        console.print(table)


@app.command()
def info(
    path: str = typer.Argument(..., help="Path to the project"),
):
    """Show project info."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        docs = store.list_documents(project.id)
        graphs = store.list_graphs(project.id)
        patches = store.list_patches(project.id)

        console.print(Panel(
            f"  ID:       {project.id}\n"
            f"  Name:     {project.name}\n"
            f"  Path:     {project.path}\n"
            f"  Created:  {project.created_at}\n"
            f"  Documents: {len(docs)}\n"
            f"  Graphs:   {len(graphs)}\n"
            f"  Patches:  {len(patches)}",
            title=f"Project: {project.name}",
        ))


@app.command()
def serve(
    path: str = typer.Argument(..., help="Path to the project"),
    port: int = typer.Option(8000, "--port", "-p", help="Server port"),
    host: str = typer.Option("127.0.0.1", "--host", help="Server host"),
):
    """Start the local server."""
    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    console.print(f"[green]Starting Jarword server on {host}:{port}[/green]")
    console.print(f"  Project: {project.name}")
    console.print(f"  Docs:    http://{host}:{port}/docs")
    console.print(f"  API:     http://{host}:{port}/projects/{project.id}/graphs/head")

    import uvicorn
    uvicorn.run("jarword_server.app:app", host=host, port=port, reload=False)


# ─── Cognitive commands (iteration 18) ───────────────────────────────────

@app.command()
def think(
    path: str = typer.Argument(..., help="Path to the project"),
    max_cycles: int = typer.Option(3, "--max-cycles", "-c", help="Maximum cognitive cycles"),
):
    """Run a cognitive cycle on the head graph.

    Executes reasoning → contradiction detection → belief revision →
    verification. Shows what changed.
    """
    from jarword_core.orchestrator import CognitiveOrchestrator

    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            console.print("[red]Error:[/red] No graph found. Ingest a document first.")
            raise typer.Exit(1)

        console.print(f"[dim]Running cognitive cycle on graph {graph.id}...[/dim]")
        orchestrator = CognitiveOrchestrator(max_cycles=max_cycles)
        result = orchestrator.cycle(graph)

        if result.final_graph and result.final_graph.id != graph.id:
            store.save_graph(result.final_graph)

        table = Table(title="Cognitive Cycle Results")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="green")
        table.add_row("Input graph", result.input_graph_id)
        table.add_row("Final graph", result.final_graph_id or "unchanged")
        table.add_row("Cycles completed", str(result.cycles_completed))
        table.add_row("Edges added", str(result.total_edges_added))
        table.add_row("Beliefs revised", str(result.total_beliefs_revised))
        table.add_row("Contradictions found", str(result.total_contradictions_found))
        table.add_row("Events published", str(result.total_events_published))
        console.print(table)


@app.command()
def explain(
    path: str = typer.Argument(..., help="Path to the project"),
    node_id: str = typer.Argument(..., help="Node ID to explain"),
    graph_id: str = typer.Option(None, "--graph", "-g", help="Graph ID (defaults to head)"),
):
    """Explain why a node exists in the graph.

    Shows the evidence chain, reasoning steps, and supporting/contradicting nodes.
    """
    from jarword_core.explanation import ExplanationEngine

    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        if graph_id:
            graph = store.load_graph(graph_id)
        else:
            graph = store.load_head_graph(project.id)
        if not graph:
            console.print("[red]Error:[/red] No graph found.")
            raise typer.Exit(1)

        engine = ExplanationEngine()
        explanation = engine.explain(graph, node_id)

        console.print(Panel(
            f"[bold]{explanation.node_label}[/bold]\n"
            f"  State:      {explanation.epistemic_state}\n"
            f"  Confidence: {explanation.confidence:.2f}\n\n"
            f"[dim]{explanation.summary}[/dim]",
            title=f"Explanation: {node_id}",
        ))

        if explanation.evidence:
            table = Table(title="Evidence")
            table.add_column("Source", style="cyan")
            table.add_column("Description", style="white")
            table.add_column("Confidence", style="green")
            for e in explanation.evidence:
                table.add_row(e.source, e.description, f"{e.confidence:.2f}")
            console.print(table)

        if explanation.reasoning_chain:
            table = Table(title="Reasoning Chain")
            table.add_column("Step", style="cyan")
            table.add_column("Type", style="yellow")
            table.add_column("Description", style="white")
            for i, step in enumerate(explanation.reasoning_chain):
                table.add_row(str(i + 1), step.step_type, step.description)
            console.print(table)

        if explanation.contradicting_nodes:
            console.print(f"\n[red]Contradicted by:[/red] {', '.join(explanation.contradicting_nodes)}")


@app.command()
def timeline(
    path: str = typer.Argument(..., help="Path to the project"),
):
    """Show the temporal timeline of graph changes."""
    from jarword_core.temporal import TemporalIndex, TemporalQuery

    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        graphs = store.list_graphs(project.id)
        if not graphs:
            console.print("[yellow]No graphs found.[/yellow]")
            return

        index = TemporalIndex()
        graph_map = {}
        for g_info in graphs:
            graph = store.load_graph(g_info.get("id", ""))
            if graph:
                index.add_version(graph, author=g_info.get("author", ""))
                graph_map[graph.id] = graph

        query = TemporalQuery(index, graph_map)
        timeline_entries = query.timeline()

        table = Table(title=f"Timeline — {project.name}")
        table.add_column("Timestamp", style="dim")
        table.add_column("Event", style="cyan")
        table.add_column("Description", style="white")
        for entry in timeline_entries:
            table.add_row(
                entry.timestamp[:19] if entry.timestamp else "",
                entry.event_type,
                entry.description,
            )
        console.print(table)


@app.command()
def diff(
    path: str = typer.Argument(..., help="Path to the project"),
    graph1: str = typer.Argument(..., help="First graph ID"),
    graph2: str = typer.Argument(..., help="Second graph ID"),
):
    """Compute the temporal diff between two graphs."""
    from jarword_core.temporal import diff_graphs_temporal

    try:
        project = open_project(path)
    except FileNotFoundError:
        console.print(f"[red]Error:[/red] No project found at {path}")
        raise typer.Exit(1)

    with project.store() as store:
        g1 = store.load_graph(graph1)
        g2 = store.load_graph(graph2)
        if not g1:
            console.print(f"[red]Error:[/red] Graph {graph1} not found")
            raise typer.Exit(1)
        if not g2:
            console.print(f"[red]Error:[/red] Graph {graph2} not found")
            raise typer.Exit(1)

        result = diff_graphs_temporal(g1, g2)
        summary = result.summary()

        table = Table(title=f"Diff: {graph1[:8]}... → {graph2[:8]}...")
        table.add_column("Change", style="cyan")
        table.add_column("Count", style="green")
        for key, value in summary.items():
            table.add_row(key.replace("_", " ").title(), str(value))
        console.print(table)

        if result.nodes_added:
            console.print("\n[green]Nodes added:[/green]")
            for n in result.nodes_added:
                console.print(f"  + {n.label} ({n.kind.value})")

        if result.nodes_removed:
            console.print("\n[red]Nodes removed:[/red]")
            for n in result.nodes_removed:
                console.print(f"  - {n.label} ({n.kind.value})")

        if result.epistemic_changes:
            console.print("\n[yellow]Epistemic changes:[/yellow]")
            for node, from_state, to_state in result.epistemic_changes:
                console.print(f"  ~ {node.label}: {from_state.value} → {to_state.value}")


if __name__ == "__main__":
    app()
