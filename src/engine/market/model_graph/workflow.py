"""Traditional ReAct acquisition, extraction and review under one shared call budget."""

import json
from hashlib import sha256
from typing import Any
from uuid import uuid4

from src.core.config import get_settings
from src.core.exceptions import BusinessError
from src.core.page_work import PageCancelled, PageWork, context

from .config import config
from .disclosures import company_key, publication_date
from .topology import company_layers, layered_view
from .validation import apply_review, validate_graph


class ResearchWorkflow:
    def __init__(self, request, skill_text, corpus, generation, cancelled, emit, *, isolate_sources=False):
        self.request, self.skill = request, skill_text
        self.corpus, self.generation = corpus, generation
        self.cancelled, self.emit = cancelled, emit
        center = {"id": request["symbol"], "name": request["company_name"], "type": "stock", "is_center": True}
        self.graph: dict[str, Any] = layered_view({"nodes": [center], "edges": []}, request["depth"])
        self.calls = 0
        self.isolate_sources = isolate_sources
        self.layer = 1
        self.focus = [center]
        self.stop_reason = ""
        self.attempted_urls: set[str] = set()

    def source(self, method, value=None):
        if not self.isolate_sources:
            return getattr(self.corpus, method)(*(() if value is None else (value,)))
        from src.frontend.page_reads import read

        operation = {
            "load_local": "graph_local",
            "load_reference": "graph_reference",
            "load_dimensions": "graph_dimensions",
            "read": "graph_read",
            "search": "graph_search",
            "search_dimensions": "graph_search_dimensions",
        }[method]
        lifetime = PageWork(uuid4().hex, 1, cancelled=self.cancelled)
        try:
            with context(lifetime):
                result = read(operation, (self.request, value), {})
        except PageCancelled:
            raise InterruptedError("Graph source acquisition cancelled") from None
        if method in {"search", "search_dimensions", "load_dimensions"}:
            return result
        rows = [result] if method == "read" else result
        added = []
        for row in rows:
            source = self.corpus.add(
                row["title"],
                row["text"],
                url=row["url"],
                published_at=row["published_at"],
                provenance=row["provenance"],
                document_id=row["document_id"],
                report_period=row.get("report_period"),
            )
            if row.get("disclosure_claims"):
                source["disclosure_claims"] = row["disclosure_claims"]
                source["coverage"] = row["coverage"]
            added.append(source)
        return added[0] if method == "read" else None

    def generate(self, stage, proposed=None):
        if self.cancelled():
            raise InterruptedError("Graph research cancelled or timed out")
        if self.calls >= config()["limits"]["calls"]:
            raise ValueError("Graph model-call budget exhausted")
        self.calls += 1
        prompt = config()["prompts"][stage].format(
            skill=self.skill,
            target=json.dumps({"id": self.request["symbol"], "name": self.request["company_name"]}, ensure_ascii=False),
            as_of=self.request["as_of"],
            relations=json.dumps(config()["relations"], ensure_ascii=False),
            sources=json.dumps(
                {
                    "originals": self.corpus.prompt_sources(),
                    "discovery_only": self.corpus.candidates if stage == "planner" else [],
                },
                ensure_ascii=False,
            ),
            graph=json.dumps(proposed if proposed is not None else self.graph, ensure_ascii=False),
            focus=json.dumps({"layer": self.layer, "companies": self.focus}, ensure_ascii=False),
            language="Simplified Chinese" if self.request.get("language", "zh") == "zh" else "English",
        )
        self.emit(
            "model_call", {"stage": stage, "call": self.calls, "sources": len(self.corpus.sources), "layer": self.layer}
        )
        return self.generation.complete(prompt)

    def load_sources(self, *, tolerate_unavailable=False):
        self.source("load_local")
        for url in self.request["urls"]:
            if self.cancelled():
                raise InterruptedError("Graph research cancelled")
            self.attempted_urls.add(url)
            try:
                row = self.source("read", url)
            except (BusinessError, OSError, RuntimeError, ValueError):
                if not tolerate_unavailable:
                    raise
                self.emit("source_unavailable", {"layer": self.layer})
                continue
            self.emit("source_read", {"source_id": row["id"]})

    def add_disclosed_control(self):
        sources = [row for row in self.corpus.sources if row.get("disclosure_claims")]
        if not sources:
            return
        names = {company_key(self.request["company_name"])}
        for row in self.corpus.sources:
            if row["provenance"] != "current_company_profile":
                continue
            names.update(
                company_key(line.split(":", 1)[1]) for line in row["text"].splitlines() if line.startswith("公司全称:")
            )
        identifiers = dict.fromkeys(names, self.request["symbol"])
        nodes, edges = {}, []
        for source in sources:
            for claim in source["disclosure_claims"]:
                for key in ("source", "target"):
                    name = claim[key]
                    if name not in identifiers:
                        identifier = "company:" + sha256(name.encode()).hexdigest()[:16]
                        identifiers[name] = identifier
                        nodes[identifier] = {"id": identifier, "name": name, "type": "company"}
                edges.append(
                    {
                        "source": identifiers[claim["source"]],
                        "target": identifiers[claim["target"]],
                        "relation_type": claim["relation_type"],
                        "description": claim["quote"],
                        "classification": "stated",
                        "evidence": [{"source_id": source["id"], "quote": claim["quote"]}],
                    }
                )
        self.graph = validate_graph(
            {"nodes": list(nodes.values()), "edges": edges},
            self.corpus,
            self.request,
            self.graph,
            source_kind="issuer_disclosure",
        )

    def load_dimensions(self):
        if get_settings().data_mode != "real":
            return
        self.emit("dimension_sources", {})
        try:
            rows = self.source("load_dimensions")
        except (BusinessError, OSError, RuntimeError, ValueError):
            self.emit("source_unavailable", {"layer": self.layer})
            return
        grouped: dict[tuple, list] = {}
        for row in rows:
            key = (row["url"], row["published_at"], row["report_period"])
            grouped.setdefault(key, []).append(row)
        nodes, edges = {}, []
        for (url, published, period), records in grouped.items():
            try:
                source = self.corpus.add(
                    records[0]["title"],
                    "\n".join(row["text"] for row in records),
                    url=url,
                    published_at=published,
                    report_period=period,
                    provenance="listing_public_record",
                )
            except (BusinessError, ValueError):
                continue
            for row in records:
                nodes[row["node"]["id"]] = row["node"]
                edges.append({**row["edge"], "evidence": [{"source_id": source["id"], "quote": row["text"]}]})
        if edges:
            self.graph = validate_graph(
                {"nodes": list(nodes.values()), "edges": edges},
                self.corpus,
                self.request,
                self.graph,
                source_kind="listing_record",
            )

    def expand(self):
        searches = config()["expansion"]["searches"]
        self.corpus.candidates = []
        candidates: dict[str, dict] = {}
        if get_settings().data_mode == "real":
            branches = searches if self.layer == 1 else ("company", "capital")
            limit = config()["reference_sources"]["disclosure_query_limit"]
            queries = [
                (branch, searches[branch].format(company=node["name"])) for node in self.focus for branch in branches
            ][:limit]
            try:
                for row in self.source("search_dimensions", queries):
                    if row["url"] not in self.attempted_urls:
                        candidates.setdefault(row["url"], row)
            except (BusinessError, OSError, RuntimeError, ValueError):
                pass
        else:
            self.company_candidates(searches["company"], candidates)
        self.corpus.candidates = list(candidates.values())
        self.emit("search_candidates", {"count": len(candidates), "layer": self.layer})
        if not candidates:
            return False
        return self.read_discovered(candidates)

    def company_candidates(self, template, candidates):
        limits = config()["limits"]
        for company in self.focus:
            try:
                rows = self.source("search", template.format(company=company["name"]))
            except (BusinessError, OSError, RuntimeError, ValueError):
                continue
            for row in rows[: limits["frontier_width"] * limits["reads_per_layer"]]:
                if row["url"] not in self.attempted_urls:
                    candidates.setdefault(row["url"], row)

    def read_discovered(self, candidates):
        limits = config()["limits"]
        action = self.generate("planner")
        if action.get("action") == "finish":
            return False
        if action.get("action") != "read":
            raise ValueError("Select discovered originals to read")
        urls = action.get("urls", [action.get("url")])
        if not isinstance(urls, list) or any(not isinstance(url, str) or url not in candidates for url in urls):
            raise ValueError("Choose a discovered original URL to read")
        count = len(self.corpus.sources)
        for url in list(dict.fromkeys(urls))[: limits["reads_per_layer"]]:
            self.attempted_urls.add(url)
            try:
                row = self.source("read", url)
            except (BusinessError, OSError, RuntimeError, ValueError):
                self.emit("source_unavailable", {"layer": self.layer})
                continue
            self.emit("source_read", {"source_id": row["id"], "layer": self.layer})
        return len(self.corpus.sources) > count

    def review(self):
        extracted = self.generate("extract")
        for attempt in range(config()["limits"]["validation_retries"] + 1):
            try:
                proposed = validate_graph(extracted, self.corpus, self.request, self.graph)
                break
            except ValueError as exc:
                if attempt == config()["limits"]["validation_retries"] or self.calls + 2 > config()["limits"]["calls"]:
                    raise
                self.emit("validation_repair", {"attempt": attempt + 1, "reason": str(exc)})
                extracted = self.generate("repair", {"extraction": extracted, "validation_reason": str(exc)})
        retained = self.graph["edges"]
        reviewed = {edge["edge_id"] for edge in retained}
        delta = {**proposed, "edges": [edge for edge in proposed["edges"] if edge["edge_id"] not in reviewed]}
        if delta["edges"]:
            self.graph = apply_review(delta, self.generate("review", delta), retained=retained)

    def next_frontier(self):
        supported = [edge for edge in self.graph["edges"] if edge["classification"] == "stated" and not edge["expired"]]
        layers = company_layers({**self.graph, "edges": supported}, self.request["depth"])
        frontier = [node for node in self.graph["nodes"] if layers.get(node["id"]) == self.layer]
        counts: dict[str, int] = {}
        for edge in supported:
            for endpoint in (edge["source"], edge["target"]):
                counts[endpoint] = counts.get(endpoint, 0) + len(edge["evidence_items"])
        frontier.sort(key=lambda node: (-counts.get(node["id"], 0), node["name"], node["id"]))
        return frontier[: config()["limits"]["frontier_width"]]

    def run(self, provider_unavailable=False):
        if provider_unavailable:
            self.load_dimensions()
            if any(publication_date(url) for url in self.request["urls"]):
                self.load_sources(tolerate_unavailable=True)
                self.load_company_profile()
                self.add_disclosed_control()
            self.stop_reason = "provider_unavailable"
            return "partial" if self.graph["edges"] else "failed"
        self.load_sources()
        seeded = bool(self.corpus.sources)
        self.load_dimensions()
        if not seeded or any(row.get("disclosure_claims") for row in self.corpus.sources):
            self.load_company_profile()
        self.add_disclosed_control()
        for layer in range(1, self.request["depth"] + 1):
            self.layer = layer
            self.emit("research_layer", {"layer": self.layer, "total": self.request["depth"]})
            if self.calls + 3 > config()["limits"]["calls"]:
                self.stop_reason = "call_budget"
                break
            if self.layer > 1 or not seeded:
                found = self.expand()
                if not found and (not self.corpus.sources or (self.layer > 1 and not seeded)):
                    self.stop_reason = "no_new_sources"
                    break
            self.review()
            self.emit("graph_reviewed", {"layer": self.layer, "edges": len(self.graph["edges"])})
            if self.layer < self.request["depth"]:
                self.focus = self.next_frontier()
                if not self.focus:
                    self.stop_reason = "no_reviewed_frontier"
                    break
        if self.cancelled():
            raise InterruptedError("Graph research cancelled or timed out")
        supported = [edge for edge in self.graph["edges"] if edge["classification"] == "stated" and not edge["expired"]]
        achieved = max(company_layers({**self.graph, "edges": supported}, self.request["depth"]).values())
        if achieved >= self.request["depth"]:
            self.stop_reason = ""
            return "completed"
        self.stop_reason = self.stop_reason or "no_reviewed_frontier"
        return "partial"

    def load_company_profile(self):
        try:
            self.source("load_reference")
        except (BusinessError, OSError, RuntimeError, ValueError):
            self.emit("source_unavailable", {"layer": self.layer})
