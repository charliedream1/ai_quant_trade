"""Research graph labels preserve business semantics without rule-weight claims."""

from collections import defaultdict
from html import escape
from math import cos, pi, sin, tau
from textwrap import wrap
from typing import Any

from src.engine.market.model_graph.config import config
from src.engine.market.model_graph.topology import paths

from .visuals import relation_figure


def layer_positions(nodes):
    layers = defaultdict(list)
    for node in nodes:
        layers[node.get("layer", 0)].append(node)
    coordinates = {}
    for layer, group in layers.items():
        group.sort(key=lambda node: (node["type"], node["name"], node["id"]))
        for index, node in enumerate(group):
            coordinates[node["id"]] = (layer, (len(group) - 1) / 2 - index)
    return coordinates


def network_positions(graph, center):
    """Allocate neighboring angles to related nodes, using saved layers as radii."""
    nodes = {node["id"]: node for node in graph["nodes"]}
    if center not in nodes:
        center = next(iter(nodes))
    routes = paths(graph)
    relations = config()["relations"]
    children: dict[str, list[str]] = defaultdict(list)
    branches = {}
    for key in nodes.keys() - {center}:
        edges = routes.get(key, [])
        parent = center
        if edges:
            edge = edges[-1]
            parent = edge["target"] if edge["source"] == key else edge["source"]
            branches[key] = relations[edge["relation_type"]]["branch"]
        children[parent].append(key)

    def order(key):
        return branches.get(key, ""), nodes[key]["name"], key

    weights: dict[str, int] = {}
    for key in sorted(nodes, key=lambda item: nodes[item].get("layer", 0), reverse=True):
        weights[key] = sum(weights.get(child, 1) for child in children[key]) or 1
    first_ring = config()["ui"]["network_first_ring"]
    coordinates = {center: (0.0, 0.0)}

    def place(parent, start, span):
        for key in sorted(children[parent], key=order):
            arc = span * weights[key] / weights[parent]
            angle = start + arc / 2
            radius = first_ring + max(0, nodes[key].get("layer", 1) - 1)
            coordinates[key] = (radius * cos(angle), radius * sin(angle))
            place(key, start, arc)
            start += arc

    place(center, pi / 2, tau)
    return coordinates


def model_relation_figure(graph, center, language="en"):
    nodes, edges = graph["nodes"], graph["edges"]
    style = config()["ui"]
    index = 0 if language == "zh" else 1

    def edge_label(edge):
        relation = config()["relations"][edge["relation_type"]]
        status = style["evidence_labels"]["expired" if edge["expired"] else edge["classification"]][index]
        return f"{relation['zh' if index == 0 else 'label']} · {status}"

    columns = layer_positions(nodes)
    network = any(y for _, y in columns.values())
    coordinates = network_positions(graph, center) if network else columns
    figure = relation_figure(nodes, edges, center, coordinates=coordinates)
    dense = len(edges) > style["edge_label_limit"]
    pairs: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for edge in edges:
        if config()["relations"][edge["relation_type"]]["direction"] != "undirected":
            sx, sy = coordinates[edge["source"]]
            tx, ty = coordinates[edge["target"]]
            figure.add_annotation(
                x=sx + (tx - sx) * style["arrow_end_fraction"],
                y=sy + (ty - sy) * style["arrow_end_fraction"],
                ax=sx + (tx - sx) * style["arrow_start_fraction"],
                ay=sy + (ty - sy) * style["arrow_start_fraction"],
                xref="x",
                yref="y",
                axref="x",
                ayref="y",
                showarrow=True,
                arrowhead=style["arrow_head"],
                arrowsize=style["arrow_size"],
                text="",
            )
        pair = tuple(sorted((edge["source"], edge["target"])))
        pairs.setdefault(pair, []).append(edge)
    edge_points = []
    for (source, target), relations in pairs.items():
        sx, sy = coordinates[source]
        tx, ty = coordinates[target]
        x, y = (sx + tx) / 2, (sy + ty) / 2
        text = "<br>".join(
            "<br>".join(escape(line) for line in wrap(edge_label(edge), style["edge_label_chars"]))
            for edge in relations
        )
        edge_points.append((x, y, relations[0]["edge_id"], text))
        if not dense:
            figure.add_annotation(
                x=x,
                y=y,
                text=text,
                showarrow=False,
                bgcolor=style["label_background"],
                font={"size": style["edge_font_size"]},
            )
    for trace in figure.data:
        if trace.mode == "lines":
            relation = str(trace.legendgroup).removesuffix("_inference")
            branch = config()["relations"][relation]["branch"]
            trace.line.color = style["relation_colors"].get(relation, style["branch_colors"][branch])
            matching = next(
                edge
                for edge in edges
                if edge["relation_type"] == relation
                and (edge["classification"] != "stated") == str(trace.legendgroup).endswith("_inference")
            )
            trace.name = edge_label(matching)
            trace.hoverinfo = "skip"
            trace.hovertext = None
        elif trace.mode == "markers+text":
            node_type = trace.customdata[0][1]
            label = style["node_labels"][node_type][index]
            trace.name = label
            trace.marker.color = style["node_colors"].get(node_type, style["node_colors"]["company"])
            trace.text = ["<br>".join(wrap(label, style["node_label_chars"])) for label in trace.text]
            if network:
                trace.textposition = [
                    "top center" if row[0] == center else "middle right" if x >= 0 else "middle left"
                    for x, row in zip(trace.x, trace.customdata, strict=True)
                ]
            elif dense:
                trace.textposition = "middle left"
            if dense:
                trace.marker.size = style["dense_marker_size"]
            prefix = "<b>%{customdata[6]}</b><br>" + label
            trace.hovertemplate = (
                prefix
                + ("<br>层级 %{customdata[3]}" if index == 0 else "<br>Layer %{customdata[3]}")
                + "<extra></extra>"
            )
    if edge_points:
        xs, ys, edge_ids, labels = zip(*edge_points, strict=True)
        figure.add_scatter(
            x=xs,
            y=ys,
            mode="markers",
            text=labels,
            customdata=[["edge", key] for key in edge_ids],
            marker={"size": style["edge_target_size"], "opacity": 0},
            hovertemplate="%{text}<extra></extra>",
            showlegend=False,
        )
    if network:
        for axis, update in enumerate((figure.update_xaxes, figure.update_yaxes)):
            extent = max(abs(point[axis]) for point in coordinates.values())
            extent = max(extent, style["network_first_ring"]) * style["network_padding"]
            update(range=[-extent, extent])
    else:
        layers = sorted({x for x, _ in columns.values()})
        figure.update_xaxes(
            visible=True,
            tickmode="array",
            tickvals=layers,
            ticktext=[(f"第 {layer} 层" if layer else "标的") if index == 0 else f"L{layer}" for layer in layers],
            showgrid=False,
            zeroline=False,
            fixedrange=False,
        )
    if dense and not network:
        largest_layer = max(y for _, y in columns.values()) * 2 + 1
        figure.update_layout(
            height=max(figure.layout.height, int(largest_layer) * style["dense_row_height"] + style["dense_margin"])
        )
    figure.update_layout(title=None)
    return figure
