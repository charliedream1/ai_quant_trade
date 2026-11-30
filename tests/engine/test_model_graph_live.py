"""Opt-in actual CLI Skill workflow and original corporate-source acceptance."""

import json
import os
from pathlib import Path
from time import monotonic, sleep

import pytest
import yaml
from loguru import logger

from src.engine.market.model_graph.service import GraphResearchService

pytestmark = pytest.mark.skipif(os.environ.get("MODEL_GRAPH_LIVE") != "1", reason="Explicit live CLI acceptance only")


def test_actual_cli_graphs_from_corporate_originals(client):
    policy = yaml.safe_load(Path(__file__).with_name("model_graph_live.yaml").read_text(encoding="utf-8"))
    output = Path(os.environ["MODEL_GRAPH_LIVE_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    summary = []
    service = GraphResearchService()
    for case in policy["cases"]:
        if os.environ.get("MODEL_GRAPH_LIVE_CASE") and os.environ["MODEL_GRAPH_LIVE_CASE"] != case["name"]:
            continue
        row = service.start(
            {
                "symbol": case["symbol"],
                "market": case["market"],
                "backend": policy["backend"],
                "model_name": policy["model_name"],
                "depth": 1,
                "lookback_days": policy["lookback_days"],
                "urls": case["urls"],
            }
        )
        deadline = monotonic() + 360
        while monotonic() < deadline:
            current = service.detail(row["run_id"])
            if current["status"] not in {"queued", "running"}:
                break
            sleep(0.5)
        else:
            service.store.cancel(row["run_id"])
            raise AssertionError("Live graph exceeded acceptance deadline")
        record = {"case": case, "run": current, "events": service.store.events(row["run_id"])}
        if current["status"] in {"completed", "partial"}:
            record["graph"] = service.store.result(row["run_id"])
        summary.append(record)
        (output / "results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(
            "Actual graph case={} status={} error={} calls={}",
            case["name"],
            current["status"],
            current.get("error"),
            current.get("model_calls"),
        )
    assert summary, "No configured live case was selected"
    for item in summary:
        graph = item.get("graph") or {}
        assert item["run"]["status"] == "completed", item["run"]
        assert graph["calls"] and all(call["backend"] == policy["backend"] for call in graph["calls"])
        expected = item["case"]["expected_entity"].casefold()
        identifiers = {node["id"] for node in graph["nodes"] if expected in node["name"].casefold()}
        assert any(
            edge["relation_type"] == item["case"]["expected_relation"]
            and identifiers & {edge["source"], edge["target"]}
            for edge in graph["edges"]
        ), graph["edges"]
