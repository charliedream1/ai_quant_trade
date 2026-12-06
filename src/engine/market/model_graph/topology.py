"""Compute company layers and attach sourced context to their parent companies."""

from collections import deque
from typing import Any

from .config import config


def company_layers(graph: dict, depth: int) -> dict[str, int]:
    policy = config()
    entity_types = policy["expansion"]["entity_types"]
    neighbors: dict[str, set[str]] = {
        node["id"]: set() for node in graph["nodes"] if node.get("type", "company") in entity_types
    }
    for edge in graph["edges"]:
        source, target = edge["source"], edge["target"]
        if policy["relations"][edge["relation_type"]].get("expand") and source in neighbors and target in neighbors:
            neighbors[source].add(target)
            neighbors[target].add(source)
    center = graph["nodes"][0]["id"]
    layers = {center: 0}
    queue = deque([center])
    while queue:
        node = queue.popleft()
        if layers[node] >= depth:
            continue
        for neighbor in sorted(neighbors.get(node, ())):
            if neighbor not in layers:
                layers[neighbor] = layers[node] + 1
                queue.append(neighbor)
    return layers


def layered_view(graph: dict, depth: int) -> dict:
    """A board, event, or product cannot create a company-to-company hop."""
    layers = company_layers(graph, depth)
    nodes = {node["id"]: node for node in graph["nodes"]}
    policy = config()["expansion"]
    company_types = policy["entity_types"]
    side_layers: dict[str, int] = {}
    edges = []
    for edge in graph["edges"]:
        source, target = edge["source"], edge["target"]
        if source in layers and target in layers:
            edges.append(edge)
            continue
        parent, child = (source, target) if source in layers else (target, source)
        if parent in layers and nodes[child].get("type", "company") not in company_types:
            distance = layers[parent] + 1
            side_layers[child] = min(distance, side_layers.get(child, distance))
            edges.append(edge)
    visible = layers | side_layers
    membership_peers: dict[str, set[str]] = {}
    contextual: dict[str, int] = {}
    for edge in graph["edges"]:
        board, peer = edge["source"], edge["target"]
        if (
            edge["relation_type"] in policy["membership_types"]
            and board in side_layers
            and peer not in layers
            and nodes[peer].get("type", "company") in company_types
        ):
            peers = membership_peers.setdefault(board, set())
            if len(peers) >= policy["peers_per_board"] and peer not in peers:
                continue
            peers.add(peer)
            distance = side_layers[board] + 1
            contextual[peer] = min(distance, contextual.get(peer, distance))
            edges.append(edge)
    visible.update(contextual)
    return {
        **graph,
        "requested_depth": depth,
        "achieved_depth": max(layers.values()),
        "nodes": [
            {**node, "layer": visible[key], "context_only": key in contextual}
            for key, node in nodes.items()
            if key in visible
        ],
        "edges": edges,
    }


def paths(graph: dict) -> dict[str, list[dict[str, Any]]]:
    """Find shortest displayed paths, preferring company chains at each level."""
    nodes = {node["id"]: node for node in graph["nodes"]}
    if not nodes:
        return {}
    neighbors: dict[str, list[tuple[str, dict]]] = {key: [] for key in nodes}
    for edge in graph["edges"]:
        neighbors[edge["source"]].append((edge["target"], edge))
        neighbors[edge["target"]].append((edge["source"], edge))
    center = next(iter(nodes))
    result: dict[str, list[dict[str, Any]]] = {center: []}
    queue = deque([center])
    while queue:
        node = queue.popleft()
        for peer, edge in neighbors[node]:
            if peer not in result and nodes[peer]["layer"] == nodes[node]["layer"] + 1:
                result[peer] = [*result[node], edge]
                queue.append(peer)
    return result


def branch_view(graph: dict, branch: str) -> dict:
    if branch == "all":
        return graph
    path_by_node = paths(graph)
    memberships = branch_edges(graph)
    selected = {}
    for edge in memberships.get(branch, []):
        for row in [*path_by_node.get(edge["source"], []), *path_by_node.get(edge["target"], []), edge]:
            selected[row["edge_id"]] = row
    connected = {graph["nodes"][0]["id"]} | {row[key] for row in selected.values() for key in ("source", "target")}
    return {
        **graph,
        "nodes": [row for row in graph["nodes"] if row["id"] in connected],
        "edges": list(selected.values()),
    }


def branch_edges(graph: dict) -> dict[str, list[dict]]:
    """Use the same relationship membership for counts and filtered views."""
    policy = config()["relations"]
    nodes = {node["id"]: node["type"] for node in graph["nodes"]}
    catalog: dict[str, list[dict]] = {}
    for edge in graph["edges"]:
        relation = policy[edge["relation_type"]]
        branch = relation["branch"]
        catalog.setdefault(branch, []).append(edge)
        if (
            branch == "capital"
            and relation.get("expand")
            and all(nodes[edge[key]] in {"stock", "company"} for key in ("source", "target"))
        ):
            catalog.setdefault("company", []).append(edge)
    return catalog
