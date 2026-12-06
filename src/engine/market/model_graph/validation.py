"""Reject fabricated sources, invalid identities and dangling graph structures."""

import re
from collections import deque
from datetime import date
from hashlib import sha256

from src.core.network_policy import validate_url

from .config import config
from .topology import layered_view


def normalized(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def validate_graph(value, corpus, request, previous=None, *, source_kind="cli-skill-research"):
    limits = config()["limits"]
    if not isinstance(value.get("nodes"), list) or not isinstance(value.get("edges"), list):
        raise ValueError("Graph response requires nodes and edges arrays")
    if len(value["nodes"]) > limits["nodes"] or len(value["edges"]) > limits["edges"]:
        raise ValueError("Graph response exceeds size budget")
    target = request["symbol"]
    nodes = {target: {"id": target, "name": request.get("company_name") or target, "type": "stock", "is_center": True}}
    nodes.update({row["id"]: row for row in (previous or {}).get("nodes", [])})
    aliases = {node_key(row["type"], row["name"]): key for key, row in nodes.items()}
    incoming: dict[str, str] = {}
    for row in value["nodes"]:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("name"), str):
            raise ValueError("Invalid graph entity")
        identifier = row["id"].strip()
        if not identifier or len(identifier) > limits["input_chars"] or len(row["name"]) > limits["input_chars"]:
            raise ValueError("Graph entity exceeds input budget")
        if identifier in incoming:
            raise ValueError("Duplicate graph entity")
        if identifier == target:
            incoming[identifier] = target
            continue
        kind = row.get("type", "company")
        if kind not in config()["node_types"]:
            raise ValueError("Unsupported graph entity type")
        name = normalized(row["name"])
        key = node_key(kind, name)
        if not name or (identifier in nodes and key != node_key(nodes[identifier]["type"], nodes[identifier]["name"])):
            raise ValueError("Graph entity ID was reused for a different identity")
        canonical = aliases.setdefault(key, identifier)
        incoming[identifier] = canonical
        if canonical not in nodes:
            nodes[canonical] = {
                "id": canonical,
                "name": name,
                "type": "company" if kind == "stock" else kind,
                "symbol": "",
                "identity_status": "unresolved_name",
            }
    originals = {row["id"]: row for row in corpus.sources}
    edges = list((previous or {}).get("edges", []))
    seen = {row["edge_id"] for row in edges}
    for row in value["edges"]:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(key), str) for key in ("source", "target", "relation_type")
        ):
            raise ValueError("Invalid graph relation endpoints or type")
        source = incoming.get(row["source"], row["source"])
        target_id = incoming.get(row["target"], row["target"])
        relation = row["relation_type"]
        if (
            source not in nodes
            or target_id not in nodes
            or source == target_id
            or relation not in config()["relations"]
        ):
            raise ValueError("Invalid graph relation endpoints or type")
        relation_policy = config()["relations"][relation]
        company_types = config()["expansion"]["entity_types"]
        if nodes[source]["type"] not in relation_policy.get("source_types", company_types) or nodes[target_id][
            "type"
        ] not in relation_policy.get("target_types", company_types):
            raise ValueError("Relation direction disagrees with the source and target entity types")
        classification = row.get("classification")
        if classification not in {"stated", "inference", "candidate"}:
            raise ValueError("Invalid relation classification")
        references = row.get("evidence")
        if not isinstance(references, list) or not references:
            raise ValueError("Every relation requires original evidence")
        validated = []
        for reference in references:
            if not isinstance(reference, dict):
                raise ValueError("Invalid relation citation")
            original = originals.get(reference.get("source_id"))
            span_id = reference.get("quote_id")
            span = original.get("quote_spans", {}).get(span_id) if original and span_id else None
            if span_id and span is None:
                raise ValueError("Relation quote span is unknown")
            quoted = reference.get("quote", span or "")
            quote = normalized(quoted)
            if span is not None and quote != normalized(span):
                raise ValueError("Relation quote span was altered")
            if not original or not quote or quote not in normalized(original["text"]):
                raise ValueError("Relation citation is unknown or altered")
            if original["url"]:
                validate_url(original["url"])
            if request["as_of"] < date.today().isoformat() and not original["date_verified"]:
                classification = "candidate"
            validated.append(
                {
                    "source_id": original["id"],
                    "quote": quoted,
                    "quote_id": span_id,
                    "title": original["title"],
                    "url": original["url"],
                    "published_at": original["published_at"],
                    "report_period": original.get("report_period"),
                    "first_seen_at": original["first_seen_at"],
                    "coverage": original["coverage"],
                    "sha256": original["sha256"],
                }
            )
        for date_key in ("valid_from", "valid_to"):
            if row.get(date_key):
                date.fromisoformat(row[date_key])
        if row.get("valid_from") and row.get("valid_to") and row["valid_from"] > row["valid_to"]:
            raise ValueError("Relation validity interval is reversed")
        if row.get("valid_from") and row["valid_from"] > request["as_of"]:
            raise ValueError("Relation begins after requested date")
        if relation_policy.get("dated") and not any(row["published_at"] or row["report_period"] for row in validated):
            classification = "candidate"
        endpoints = (str(source), str(target_id))
        if relation_policy["direction"] == "undirected" and endpoints[0] > endpoints[1]:
            endpoints = (endpoints[1], endpoints[0])
        key = (
            *endpoints,
            relation,
            normalized(row.get("description", "")).casefold(),
            row.get("valid_from"),
            row.get("valid_to"),
            tuple(sorted((str(ref["source_id"]), str(ref["quote"])) for ref in validated)),
        )
        edge_id = sha256(repr(key).encode()).hexdigest()[:24]
        if edge_id in seen:
            continue
        seen.add(edge_id)
        description = str(row.get("description") or "").strip()
        if not description or len(description) > limits["input_chars"]:
            raise ValueError("Relation requires a bounded description")
        edges.append(
            {
                "edge_id": edge_id,
                "source": source,
                "target": target_id,
                "relation_type": relation,
                "relation_label": relation_policy["label"] + " [" + classification + "]",
                "classification": classification,
                "description": description,
                "evidence_items": validated,
                "valid_from": row.get("valid_from", ""),
                "valid_to": row.get("valid_to", ""),
                "expired": bool(row.get("valid_to") and row["valid_to"] < request["as_of"]),
                "temporal_status": "Source claim; continuing validity and source completeness require human review",
                "contradiction": str(row.get("contradiction") or ""),
                "weight": 1,
                "weight_kind": "display only; not a probability",
                "data_source": source_kind,
            }
        )
    if len(nodes) > limits["nodes"] or len(edges) > limits["edges"]:
        raise ValueError("Merged graph exceeds size budget")
    return layered_view(
        {"nodes": list(nodes.values()), "edges": edges, "mode": "model", "as_of": request["as_of"]}, request["depth"]
    )


def node_key(kind, name):
    return ("company" if kind == "stock" else kind, normalized(name).casefold())


def apply_review(graph, review, retained=()):
    decisions = review.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError("Reviewer must return decisions")
    identifiers = {edge["edge_id"] for edge in graph["edges"]}
    if len({row.get("edge_id") for row in decisions}) != len(decisions):
        raise ValueError("Duplicate reviewer decisions")
    if {row.get("edge_id") for row in decisions} != identifiers:
        raise ValueError("Reviewer must decide every proposed edge")
    selected = []
    for row in decisions:
        if row.get("decision") not in {"accept", "infer", "reject"} or not isinstance(row.get("reason"), str):
            raise ValueError("Invalid reviewer decision")
        edge = next(edge for edge in graph["edges"] if edge["edge_id"] == row["edge_id"])
        if row["decision"] == "reject":
            continue
        selected.append(
            {
                **edge,
                "classification": "inference" if row["decision"] == "infer" else edge["classification"],
                "relation_label": config()["relations"][edge["relation_type"]]["label"]
                + " ["
                + ("inference" if row["decision"] == "infer" else edge["classification"])
                + "]",
                "review_reason": row["reason"],
                "review_scope": "same corpus; not independent confirmation",
            }
        )
    return connected_view({**graph, "edges": merge_reviewed([*retained, *selected])})


def merge_reviewed(edges):
    claims: dict[tuple, dict] = {}
    for edge in edges:
        endpoints = (edge["source"], edge["target"])
        if config()["relations"][edge["relation_type"]]["direction"] == "undirected":
            endpoints = tuple(sorted(endpoints))
        key = (
            *endpoints,
            edge["relation_type"],
            edge["classification"],
            normalized(edge["description"]).casefold(),
            edge["valid_from"],
            edge["valid_to"],
            edge["contradiction"],
        )
        claim = claims.setdefault(key, dict(edge))
        originals = {
            (row["source_id"], row["quote"]): row for row in [*claim["evidence_items"], *edge["evidence_items"]]
        }
        claim["evidence_items"] = list(originals.values())
    return list(claims.values())


def connected_view(graph):
    """Filtering a bridge must also remove components disconnected from the target."""
    if "requested_depth" in graph:
        return layered_view(graph, graph["requested_depth"])
    center = graph["nodes"][0]["id"]
    adjacency: dict[str, set[str]] = {node["id"]: set() for node in graph["nodes"]}
    for edge in graph["edges"]:
        adjacency[edge["source"]].add(edge["target"])
        adjacency[edge["target"]].add(edge["source"])
    reached, frontier = {center: 0}, deque([center])
    while frontier:
        current = frontier.popleft()
        for neighbor in adjacency[current] - reached.keys():
            reached[neighbor] = reached[current] + 1
            frontier.append(neighbor)
    return {
        **graph,
        "edges": [edge for edge in graph["edges"] if edge["source"] in reached and edge["target"] in reached],
        "nodes": [{**node, "layer": reached[node["id"]]} for node in graph["nodes"] if node["id"] in reached],
    }
