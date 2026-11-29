"""Validate capabilities against the actual snapshot before any execution."""

from importlib.util import find_spec
from typing import Any

from src.data.etf import ETFUniverseService
from src.portfolio.research_allocations import NUMERICAL_METHODS
from src.strategy.composition.config import fail
from src.strategy.research_data.pit import resolve_metadata


def preflight(plan: dict[str, Any], snapshot: dict[str, Any], request: dict[str, Any]) -> list[str]:
    warnings = list(snapshot.get("limitations") or [])
    history = snapshot["history"]
    if request.get("require_real") and snapshot["is_mock"]:
        raise fail("unavailable", "mock source")
    if request["market"] != snapshot["market"]:
        raise fail("invalid", "snapshot market")

    def inspect(value):
        if (
            value["portfolio"]["component"] in NUMERICAL_METHODS | {"minimum_variance", "erc", "hrp"}
            and find_spec("scipy") is None
        ):
            raise fail("unavailable", "该组合优化需要 SciPy，请在本地运行环境安装 models 依赖")
        symbols = set(value["universe"]["symbols"]) & set(history) or set(history)
        if value["universe"].get("etf_pool"):
            allowed = set(ETFUniverseService().symbols(value["universe"]["etf_pool"]))
            if symbols - allowed:
                raise fail("invalid", "requested securities are outside the declared ETF pool")
        requires_sector = value["risk"]["require_sector"] or any(n["component"] == "industry" for n in value["nodes"])
        requires_sector = requires_sector or any(n["component"] == "sector_breadth" for n in value["nodes"])
        if (
            any(n["component"] == "financial_score" for n in value["nodes"])
            or value["portfolio"]["component"] == "index_enhancement"
        ):
            if snapshot.get("research_contract") != 1:
                raise fail("invalid", "dated research import required for financial/index strategies")
        if requires_sector:
            cutoff = str(
                request.get("start_date") if request["mode"] in {"backtest", "replay"} else request["end_date"]
            )
            dated_meta = resolve_metadata(snapshot.get("metadata", {}), cutoff)
            missing = [s for s in symbols if not dated_meta.get(s, {}).get("sector")]
            if missing:
                raise fail("unknown_sector", ",".join(sorted(missing)))
        elif request["mode"] in {"backtest", "replay"} and any(
            not snapshot.get("metadata", {}).get(s, {}).get("sector")
            or str(snapshot["metadata"][s].get("available_at", "9999"))[:10] > request["start_date"]
            for s in symbols
        ):
            warnings.append("historical_sector_unavailable")
        if any(n["kind"] == "scorer" and n["component"] in {"lightgbm", "xgboost", "mlp"} for n in value["nodes"]):
            calendars = [
                tuple(row["date"] for row in history[s] if row["date"] <= request["end_date"]) for s in sorted(symbols)
            ]
            if len(set(calendars)) > 1:
                raise fail("invalid", "model mother universe requires aligned dates")
        for child in value["sleeves"]:
            inspect(child["definition"])

    inspect(plan)
    return warnings
