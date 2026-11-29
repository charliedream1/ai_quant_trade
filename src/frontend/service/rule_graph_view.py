"""Render one saved rule-graph artifact without additional provider reads."""

from src.core.diagnostics_config import diagnostics_config

from .foundation import RELATION_EDGE_COLUMNS, RELATION_NODE_COLUMNS, RELATION_PATH_COLUMNS, to_frame
from .visuals import relation_analysis_frame, relation_figure


def relationship_preview(graph, as_of, status):
    center = graph["symbol"]
    nodes = {node["id"]: node for node in graph["nodes"]}
    edges = [edge for edge in graph["edges"] if center in (edge["source"], edge["target"])]
    limit = diagnostics_config()["rules"]["preview_edges"]
    edges = edges[:limit]
    keys = {center} | {edge[key] for edge in edges for key in ("source", "target")}
    rows = [
        {
            "起点": nodes[edge["source"]].get("name", edge["source"]),
            "关系": edge.get("relation_label") or edge.get("type"),
            "终点": nodes[edge["target"]].get("name", edge["target"]),
            "依据": edge.get("evidence") or edge.get("reason"),
            "来源": edge.get("data_source") or graph.get("data_source"),
        }
        for edge in edges
    ]
    figure = relation_figure([nodes[key] for key in nodes if key in keys], edges, center)
    return f"已保存规则证据 · {as_of or '日期未提供'} · {status} · {len(edges)} 条直接关系", to_frame(rows), figure


def rule_graph_view(graph):
    nodes, edges = graph.get("nodes", []), graph.get("edges", [])
    summary = graph.get("summary", {})
    status = (
        f"Run `{graph.get('run_id', '')}` · {graph.get('status', 'completed')} · "
        f"{graph.get('stage', '')} · {graph.get('elapsed_ms', 0)} ms"
    )
    if graph.get("partial_reason"):
        status += "\n\n" + graph["partial_reason"]
    request = graph.get("request", {})
    status += (
        f"\n\n**Rule/data graph** · {graph.get('market', '')} · maximum hops {request.get('depth', '-')} · "
        f"{len(nodes)} entities / {len(edges)} links · source: {graph.get('data_source', 'unavailable')}."
    )
    status += "\n\nProvider and local-task relationships do not establish causality. Weights are not correctness probabilities."
    if graph.get("is_mock"):
        status += "\n\n**Explicit development fixture; simulated data.**"
    policy = diagnostics_config()["rules"]
    nodes_preview = sorted(nodes, key=lambda node: (str(node["id"]) != graph["symbol"], node.get("depth") or 0))[
        : policy["preview_nodes"]
    ]
    identifiers = {row["id"] for row in nodes_preview}
    edges_preview = [row for row in edges if row["source"] in identifiers and row["target"] in identifiers][
        : policy["preview_edges"]
    ]
    if len(nodes_preview) < len(nodes) or len(edges_preview) < len(edges):
        status += f"\n\nInteractive preview: {len(nodes_preview)} entities / {len(edges_preview)} links. Download the full graph."
    figure = relation_figure(nodes_preview, edges_preview, graph["symbol"])
    figure.update_layout(title=f"Rule relationships ({len(nodes_preview)} entities / {len(edges_preview)} links)")
    return (
        status,
        relation_analysis_frame(summary),
        to_frame(summary.get("layer_paths", []), RELATION_PATH_COLUMNS),
        to_frame(nodes_preview, RELATION_NODE_COLUMNS),
        to_frame(edges_preview, RELATION_EDGE_COLUMNS),
        figure,
    )
