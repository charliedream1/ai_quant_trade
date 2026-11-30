"""Opt-in end-to-end backtests on archived real market data and original filings."""

import json
import os
from copy import deepcopy
from pathlib import Path
from time import monotonic

import pytest
import yaml
from loguru import logger

from src.strategy.composition.config import template
from src.strategy.composition.service import PipelineService
from src.strategy.composition.validation import compile_plan
from tests.strategy.extensions.real_browser import verify_browser
from tests.strategy.extensions.real_bundle import bundle, distributions
from tests.strategy.extensions.real_oracle import verify, verify_benchmark, verify_fill_timing, verify_signals
from tests.strategy.extensions.real_sources import market, verify_financial_sources

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_REAL_STRATEGY_BACKTEST") != "1", reason="Explicit real-data opt-in required"
)
CONFIG = Path(__file__).with_name("fixtures") / "real_backtest.yaml"


def actual_request(name: str, identifier: str, cfg: dict, symbols: list) -> dict:
    definition = deepcopy(template(name))
    definition["universe"] = {"symbols": symbols}
    definition["execution"]["initial_capital"] = cfg["capital"]
    stock = symbols == cfg["stock_symbols"]
    return {
        "definition": definition,
        "mode": "backtest",
        "market": "CN",
        "agent_mode": "off",
        "require_real": True,
        "start_date": cfg["start_date"],
        "end_date": cfg["end_date"],
        "snapshot_id": identifier,
        "execution_costs": {
            "profile": "cn_a" if stock else "cn_etf",
            "validation_mode": "research",
            "buy_commission_rate": cfg["commission"],
            "sell_commission_rate": cfg["commission"],
            "slippage_rate": cfg["slippage"],
        },
    }


def test_actual_nine_strategy_backtests(client, cli_command, monkeypatch):
    import src.core.config as config_module

    monkeypatch.setenv("ALL_IN_ONE_DATA_MODE", "real")
    config_module._SETTINGS = None
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cache, output = Path(cfg["cache"]), Path(cfg["output"])
    output.mkdir(parents=True, exist_ok=True)
    original_sources = verify_financial_sources(cfg, cache)
    (output / "filing-sources.json").write_text(json.dumps(original_sources, indent=2), encoding="utf-8")
    history, actions = market(cfg, cache), distributions(cfg, cache)
    expected = [r["date"] for r in history[cfg["calendar_symbol"]]]
    assert all([r["date"] for r in rows] == expected for rows in history.values())
    (output / "corporate-actions.json").write_text(json.dumps(actions, ensure_ascii=False, indent=2), encoding="utf-8")
    bundles, identifiers = {}, {}
    for group, symbols in [
        ("cross_asset", cfg["etf_symbols"]),
        ("sector", cfg["sector_etfs"]),
        ("stocks", cfg["stock_symbols"]),
    ]:
        payload = bundle(cfg, history, actions, symbols)
        response = client.post("/api/v1/strategy-research/snapshots", json={"bundle": payload})
        assert response.status_code == 200, response.text
        identifier = response.json()["data"]["snapshot_id"]
        bundles[group], identifiers[group] = payload, identifier
        (output / (group + "-bundle.json")).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        inspected = cli_command("pipeline", "research-inspect", identifier)["data"]
        assert inspected["is_mock"] is False and inspected["snapshot_id"] == identifier
    summary = []
    service = PipelineService()
    cases = [
        {
            "name": name,
            "template": name,
            "group": (
                "stocks"
                if name.startswith("financial_") or name in {"index_enhancement", "sector_breadth_rotation"}
                else "sector"
                if name == "sector_etf_rotation"
                else "cross_asset"
            ),
        }
        for name in cfg["cases"]
    ] + cfg["diagnostics"]
    for case in cases:
        group = case["group"]
        payload = actual_request(case["template"], identifiers[group], cfg, list(bundles[group]["history"]))
        payload.update({key: case[key] for key in ["variant", "overrides"] if key in case})
        summary.append(run_case(client, service, case["name"], payload, bundles[group], cfg, output))
        (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        logger.info("Actual backtest | {}", summary[-1])
    payload = actual_request("financial_quality", identifiers["stocks"], cfg, cfg["stock_symbols"])
    request_file = output / "cli-request.json"
    request_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    run = cli_command("pipeline", "run", "--file", str(request_file))["data"]
    final = list(service.follow(run["id"]))[-1]["run"]
    expected = json.loads((output / "financial_quality-run.json").read_text(encoding="utf-8"))["result"]
    assert final["status"] == "finished" and final["result"]["curve"] == expected["curve"]
    verify_browser(client, cli_command.base_url, cfg, output, expected)
    (output / "runtime.json").write_text(
        json.dumps(
            {
                "data_dir": str(config_module.get_settings().data_dir),
                "base_url": cli_command.base_url,
                "snapshots": identifiers,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def run_case(client, service, name, payload, data, cfg, output):
    started = monotonic()
    response = client.post("/api/v1/strategy-pipeline-runs", json=payload)
    assert response.status_code == 200, response.text
    run = response.json()["data"]
    final = list(service.follow(run["id"]))[-1]["run"]
    (output / (name + "-run.json")).write_text(json.dumps(final, ensure_ascii=False), encoding="utf-8")
    blocked = final["status"] == "failed" and name.startswith("index_enhancement")
    assert blocked or final["status"] == "finished", (name, final.get("result"))
    result = final["result"]
    checked = verify(result, data, cfg, expected_infeasible=blocked)
    checked["max_benchmark_error"] = verify_benchmark(result, data, cfg)
    plan = compile_plan(payload["definition"], payload.get("overrides"), payload.get("variant", "baseline"))
    checked["checked_signals"] = verify_signals(service.store.events(run["id"]), data, cfg, plan)
    assert verify_fill_timing(service.store.events(run["id"])) == checked["checked_fills"]
    return {
        "strategy": name,
        "run_id": run["id"],
        "snapshot_id": payload["snapshot_id"],
        "seconds": monotonic() - started,
        "status": "blocked_infeasible" if blocked else "completed",
        "performance_scope": "partial_until_rejection" if blocked else "complete_fixed_sample",
        "decision_errors": result["decision_errors"],
        **checked,
        **{
            k: result["metrics"][k]
            for k in [
                "total_return",
                "annual_return",
                "max_drawdown",
                "sharpe_ratio",
                "benchmark_return",
                "turnover_rate",
                "total_execution_cost",
                "trade_count",
            ]
        },
    }
