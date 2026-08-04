"""Performance benchmark suite for the Jarword CogGraph runtime.

Verifies that the system handles large graphs (10K, 50K, 100K nodes) without
degrading catastrophically. Every benchmark returns a structured result so the
server endpoint and the web UI can render a consistent report.

Design notes:
- Benchmarks are *self-contained* — they generate synthetic graphs in memory
  and time real operations (creation, patch application, querying, embedding,
  semantic search, extraction). No external services are required.
- ``generate_synthetic_graph`` is the single graph factory used by every other
  benchmark so results are comparable across runs.
- Memory is estimated with ``tracemalloc`` (peak usage during the operation).
- In test mode, callers pass small scales (100, 500) to keep the suite fast.
  ``run_all_benchmarks`` defaults to the full 10K/50K/100K ladder but accepts
  an override for tests.
"""

from __future__ import annotations

import gc
import re
import time
import tracemalloc
from dataclasses import asdict, dataclass, field
from typing import Any

from jarword_core.embeddings import EmbeddingIndex, HashEmbeddingProvider
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.patch import apply_patch
from jarword_core.query import Query

# Default scale ladder for the full benchmark run.
DEFAULT_SCALES: tuple[int, ...] = (10_000, 50_000, 100_000)

# Small scales used when running inside the test suite (kept fast).
TEST_SCALES: tuple[int, ...] = (100, 500)

# Proportion of edges relative to nodes (each node gets ~10% edges).
EDGE_RATIO: float = 0.1


# ─── Result types ────────────────────────────────────────────────────────


@dataclass
class BenchmarkResult:
    """A single benchmark measurement."""

    name: str
    scale: int
    duration_ms: float
    ops_per_sec: float
    memory_mb: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkReport:
    """The full report returned by ``run_all_benchmarks``."""

    benchmarks: list[BenchmarkResult] = field(default_factory=list)
    baseline: dict[str, dict[str, float]] = field(default_factory=dict)
    regressions: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "benchmarks": [b.to_dict() for b in self.benchmarks],
            "baseline": self.baseline,
            "regressions": self.regressions,
        }


# ─── Helpers ─────────────────────────────────────────────────────────────


def _time_and_memory(func: Any) -> tuple[Any, float, float]:
    """Run ``func``, returning (result, duration_ms, peak_memory_mb).

    Uses ``tracemalloc`` to capture peak memory during the call and
    ``time.perf_counter`` for wall-clock duration.
    """
    gc.collect()
    tracemalloc.start()
    start = time.perf_counter()
    result = func()
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    peak_mb = peak / (1024.0 * 1024.0)
    return result, elapsed_ms, peak_mb


def _ops_per_sec(duration_ms: float, count: int) -> float:
    """Operations per second from a duration in ms and an operation count."""
    if duration_ms <= 0:
        return float(count) * 1000.0  # avoid div-by-zero
    return (count / duration_ms) * 1000.0


# ─── Graph generation ────────────────────────────────────────────────────


def generate_synthetic_graph(node_count: int, edge_ratio: float = EDGE_RATIO) -> CogGraph:
    """Generate a synthetic CogGraph with ``node_count`` nodes.

    Edges are proportional to nodes (``edge_ratio`` * ``node_count``). Every
    node carries provenance so it can be used in patches. Node kinds and edge
    kinds are distributed deterministically so runs are reproducible.
    """
    nodes: list[Node] = []
    for i in range(node_count):
        nodes.append(
            Node(
                id=f"n_{i}",
                label=f"Concept {i}",
                kind=NodeKind.concept if i % 2 == 0 else NodeKind.claim,
                content=f"This is concept number {i} with some content for benchmarking.",
                confidence=0.8 + (i % 20) / 100,
                provenance=[
                    Provenance(
                        document_id="doc_bench",
                        chunk_id=f"c_{i}",
                        char_start=i * 100,
                        char_end=i * 100 + 50,
                        snippet=f"snippet {i}",
                    )
                ],
            )
        )

    edge_count = max(0, int(node_count * edge_ratio))
    edges: list[Edge] = []
    for i in range(edge_count):
        src = i % node_count
        dst = (i * 7 + 3) % node_count
        if src == dst:
            dst = (dst + 1) % node_count
        edges.append(
            Edge(
                id=f"e_{i}",
                src=f"n_{src}",
                dst=f"n_{dst}",
                kind=EdgeKind.depends_on if i % 3 == 0 else EdgeKind.relates_to,
                confidence=0.7 + (i % 30) / 100,
                provenance=[
                    Provenance(
                        document_id="doc_bench",
                        chunk_id=f"c_{src}",
                        char_start=src * 100,
                        char_end=src * 100 + 50,
                        snippet=f"edge snippet {i}",
                    )
                ],
            )
        )

    return CogGraph(
        project_id="bench",
        document_ids=["doc_bench"],
        nodes=nodes,
        edges=edges,
        meta=ExtractionMeta(),
    )


# ─── Individual benchmarks ───────────────────────────────────────────────


def benchmark_graph_creation(node_count: int) -> BenchmarkResult:
    """Time to generate a CogGraph with ``node_count`` nodes."""
    graph, duration_ms, memory_mb = _time_and_memory(
        lambda: generate_synthetic_graph(node_count)
    )
    ops = _ops_per_sec(duration_ms, node_count)
    return BenchmarkResult(
        name="graph_creation",
        scale=node_count,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


def benchmark_patch_application(graph: CogGraph, patch_count: int) -> BenchmarkResult:
    """Time to apply ``patch_count`` sequential patches to ``graph``.

    Each patch adds a single new node (with provenance) and an edge connecting
    it to an existing node. Patches are applied sequentially so the version
    chain grows — this exercises the full validate → apply → copy path.
    """
    base = graph
    base_node_ids = [n.id for n in base.nodes]
    if not base_node_ids:
        raise ValueError("benchmark_patch_application requires a non-empty graph")

    def run() -> CogGraph:
        nonlocal base
        current = base
        for i in range(patch_count):
            new_node = Node(
                id=f"bn_{i}",
                label=f"Benchmark Node {i}",
                kind=NodeKind.evidence,
                content=f"Patch-generated node {i}",
                provenance=[
                    Provenance(
                        document_id="doc_bench",
                        chunk_id=f"bp_{i}",
                        char_start=i * 50,
                        char_end=i * 50 + 20,
                        snippet=f"patch snippet {i}",
                    )
                ],
            )
            target = base_node_ids[i % len(base_node_ids)]
            new_edge = Edge(
                id=f"be_{i}",
                src=new_node.id,
                dst=target,
                kind=EdgeKind.supports,
                provenance=[
                    Provenance(
                        document_id="doc_bench",
                        chunk_id=f"bp_{i}",
                        char_start=i * 50,
                        char_end=i * 50 + 20,
                        snippet=f"patch edge snippet {i}",
                    )
                ],
            )
            patch = GraphPatch(
                base_id=current.id,
                author="benchmark",
                intent="Add benchmark node",
                reason="Performance test patch",
                verification="auto-verified with provenance",
                add_nodes=[new_node],
                add_edges=[new_edge],
            )
            current, _record = apply_patch(current, patch)
        return current

    _result, duration_ms, memory_mb = _time_and_memory(run)
    ops = _ops_per_sec(duration_ms, patch_count)
    return BenchmarkResult(
        name="patch_application",
        scale=patch_count,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


def benchmark_query(graph: CogGraph, query_count: int) -> BenchmarkResult:
    """Time to execute ``query_count`` structured queries over ``graph``.

    Each query filters by node kind and confidence, then resolves a
    ``depends_on`` relationship. This exercises the Query builder + GraphView
    projection path.
    """
    def run() -> int:
        total = 0
        for i in range(query_count):
            kind = NodeKind.concept if i % 2 == 0 else NodeKind.claim
            res = (
                Query(graph)
                .nodes(kind=kind, min_confidence=0.8)
                .results()
            )
            total += res.node_count
        return total

    _total, duration_ms, memory_mb = _time_and_memory(run)
    ops = _ops_per_sec(duration_ms, query_count)
    return BenchmarkResult(
        name="query",
        scale=query_count,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


def benchmark_extraction(text_size: int) -> BenchmarkResult:
    """Time to extract a CogGraph from synthetic text of ``text_size`` chars.

    Uses a lightweight deterministic extractor (sentence → claim node, word →
    concept node) so the benchmark has no external dependencies. The point is
    to measure throughput, not extraction quality.
    """
    text = _generate_synthetic_text(text_size)

    def run() -> CogGraph:
        return _deterministic_extract(text, "doc_bench")

    graph, duration_ms, memory_mb = _time_and_memory(run)
    node_count = graph.node_count() if isinstance(graph, CogGraph) else 0
    ops = _ops_per_sec(duration_ms, max(node_count, 1))
    return BenchmarkResult(
        name="extraction",
        scale=text_size,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


def benchmark_embedding(graph: CogGraph, node_count: int) -> BenchmarkResult:
    """Time to build a hash-based embedding index for ``node_count`` nodes.

    Uses ``HashEmbeddingProvider`` (no ML model required) so the benchmark is
    deterministic and runs anywhere.
    """
    # Subsample if the graph has more nodes than requested.
    if graph.node_count() > node_count:
        sub_nodes = graph.nodes[:node_count]
        sub_graph = CogGraph(
            project_id=graph.project_id,
            document_ids=graph.document_ids,
            nodes=sub_nodes,
            edges=[e for e in graph.edges if e.src in {n.id for n in sub_nodes} and e.dst in {n.id for n in sub_nodes}],
            meta=graph.meta,
        )
    else:
        sub_graph = graph

    def run() -> EmbeddingIndex:
        index = EmbeddingIndex(provider=HashEmbeddingProvider(dimension=128))
        index.index_graph(sub_graph)
        return index

    index, duration_ms, memory_mb = _time_and_memory(run)
    ops = _ops_per_sec(duration_ms, index.size)
    return BenchmarkResult(
        name="embedding",
        scale=node_count,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


def benchmark_semantic_search(graph: CogGraph, query_count: int) -> BenchmarkResult:
    """Time for ``query_count`` semantic searches over ``graph``.

    Builds the embedding index once (amortised) then runs ``query_count``
    similarity searches. The reported ops/sec reflects search throughput.
    """
    index = EmbeddingIndex(provider=HashEmbeddingProvider(dimension=128))
    index.index_graph(graph)

    queries = [f"concept {i % max(graph.node_count(), 1)}" for i in range(query_count)]

    def run() -> int:
        total = 0
        for q in queries:
            results = index.search_similar(q, graph, limit=10)
            total += len(results)
        return total

    _total, duration_ms, memory_mb = _time_and_memory(run)
    ops = _ops_per_sec(duration_ms, query_count)
    return BenchmarkResult(
        name="semantic_search",
        scale=query_count,
        duration_ms=round(duration_ms, 3),
        ops_per_sec=round(ops, 2),
        memory_mb=round(memory_mb, 3),
    )


# ─── Full suite ──────────────────────────────────────────────────────────


def run_all_benchmarks(
    scales: tuple[int, ...] | list[int] | None = None,
    patch_count: int | None = None,
    query_count: int | None = None,
) -> dict[str, Any]:
    """Run every benchmark at each scale in ``scales``.

    Returns a dict with shape::

        {
          "benchmarks": [{name, scale, duration_ms, ops_per_sec, memory_mb}, ...],
          "baseline": {name: {scale: duration_ms}},
          "regressions": [{name, scale, ratio}, ...],
        }

    The baseline is the smallest scale's duration for each benchmark name.
    A regression is flagged when a larger scale is more than 5x slower per
    node than the baseline (indicates super-linear scaling).
    """
    scale_list = list(scales) if scales is not None else list(DEFAULT_SCALES)
    scale_list = sorted(scale_list)

    results: list[BenchmarkResult] = []
    # Cache generated graphs so we don't regenerate for every benchmark.
    graph_cache: dict[int, CogGraph] = {}

    for scale in scale_list:
        # graph_creation
        results.append(benchmark_graph_creation(scale))

        # Generate (or reuse) the graph for downstream benchmarks.
        if scale not in graph_cache:
            graph_cache[scale] = generate_synthetic_graph(scale)
        graph = graph_cache[scale]

        # patch_application — keep patch count modest at large scales.
        p_count = patch_count if patch_count is not None else min(scale, 1000)
        results.append(benchmark_patch_application(graph, p_count))

        # query
        q_count = query_count if query_count is not None else min(scale, 1000)
        results.append(benchmark_query(graph, q_count))

        # extraction — text size proportional to scale (capped for speed).
        text_size = min(scale * 10, 500_000)
        results.append(benchmark_extraction(text_size))

        # embedding — index up to `scale` nodes.
        results.append(benchmark_embedding(graph, scale))

        # semantic_search
        results.append(benchmark_semantic_search(graph, q_count))

    # Build baseline: for each benchmark name, the smallest scale's duration.
    baseline: dict[str, dict[str, float]] = {}
    for r in results:
        if r.name not in baseline:
            baseline[r.name] = {}
        baseline[r.name][str(r.scale)] = r.duration_ms

    # Detect regressions: super-linear scaling relative to the smallest scale.
    regressions: list[dict[str, Any]] = []
    by_name: dict[str, list[BenchmarkResult]] = {}
    for r in results:
        by_name.setdefault(r.name, []).append(r)

    for name, group in by_name.items():
        group_sorted = sorted(group, key=lambda r: r.scale)
        if len(group_sorted) < 2:
            continue
        smallest = group_sorted[0]
        for r in group_sorted[1:]:
            # Expected linear scaling: duration should grow ~proportionally
            # with scale. ratio = actual / expected.
            expected = smallest.duration_ms * (r.scale / smallest.scale) if smallest.scale else 0
            if expected > 0:
                ratio = r.duration_ms / expected
                if ratio > 5.0:
                    regressions.append(
                        {
                            "name": r.name,
                            "scale": r.scale,
                            "baseline_ms": round(smallest.duration_ms, 3),
                            "actual_ms": round(r.duration_ms, 3),
                            "ratio": round(ratio, 2),
                        }
                    )

    report = BenchmarkReport(
        benchmarks=results,
        baseline=baseline,
        regressions=regressions,
    )
    return report.to_dict()


# ─── Synthetic text + deterministic extractor (no external deps) ─────────


_SENTENCE_SPLIT = re.compile(r"[.!?]\s+")


def _generate_synthetic_text(size: int) -> str:
    """Generate deterministic synthetic text of approximately ``size`` chars."""
    if size <= 0:
        return ""
    parts: list[str] = []
    accumulated = 0
    i = 0
    while accumulated < size:
        sentence = (
            f"Concept {i} relates to concept {i + 1}. "
            f"The system depends on component {i % 50}. "
            f"Claim {i} is supported by evidence from source {i % 100}."
        )
        parts.append(sentence)
        accumulated += len(sentence)
        i += 1
    text = " ".join(parts)
    return text[:size]


def _deterministic_extract(text: str, document_id: str) -> CogGraph:
    """A lightweight deterministic text → CogGraph extractor for benchmarks.

    Splits text into sentences (claim nodes) and extracts notable words
    (concept nodes). Edges link each claim to its constituent concepts. This
    is NOT a production extractor — it exists so the extraction benchmark has
    no dependency on the ingest package.
    """
    if not text:
        return CogGraph(project_id="bench", document_ids=[document_id])

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    nodes: list[Node] = []
    edges: list[Edge] = []
    pos = 0

    for idx, sentence in enumerate(sentences):
        start = text.find(sentence, pos)
        if start < 0:
            start = pos
        end = start + len(sentence)
        pos = end

        claim = Node(
            id=f"claim_{idx}",
            label=f"Claim {idx}",
            kind=NodeKind.claim,
            content=sentence,
            confidence=0.9,
            provenance=[
                Provenance(
                    document_id=document_id,
                    chunk_id=f"chunk_{idx}",
                    char_start=start,
                    char_end=end,
                    snippet=sentence[:80],
                )
            ],
        )
        nodes.append(claim)

        # Extract concept nodes from notable words (length > 4, alpha).
        words = re.findall(r"\b[A-Za-z]{5,}\b", sentence.lower())
        seen_words: set[str] = set()
        for w in words[:5]:  # cap concepts per sentence
            if w in seen_words:
                continue
            seen_words.add(w)
            concept_id = f"concept_{w}"
            # Avoid duplicate concept nodes.
            if not any(n.id == concept_id for n in nodes):
                nodes.append(
                    Node(
                        id=concept_id,
                        label=w.capitalize(),
                        kind=NodeKind.concept,
                        content=f"Concept extracted from word '{w}'",
                        confidence=0.7,
                        provenance=[
                            Provenance(
                                document_id=document_id,
                                chunk_id=f"chunk_{idx}",
                                char_start=start,
                                char_end=end,
                                snippet=sentence[:80],
                            )
                        ],
                    )
                )
            edges.append(
                Edge(
                    id=f"edge_{idx}_{w}",
                    src=claim.id,
                    dst=concept_id,
                    kind=EdgeKind.relates_to,
                    confidence=0.6,
                    provenance=[
                        Provenance(
                            document_id=document_id,
                            chunk_id=f"chunk_{idx}",
                            char_start=start,
                            char_end=end,
                            snippet=sentence[:80],
                        )
                    ],
                )
            )

    return CogGraph(
        project_id="bench",
        document_ids=[document_id],
        nodes=nodes,
        edges=edges,
        meta=ExtractionMeta(method="benchmark-deterministic"),
    )
