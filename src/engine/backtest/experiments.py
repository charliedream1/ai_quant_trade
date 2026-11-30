"""Immutable evidence for a parameter experiment, stored with its backtest task."""

from __future__ import annotations

import hashlib
import json
import platform
from copy import deepcopy
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from src.core.config import get_settings
from src.core.paths import SOURCE_ROOT, project_file, relative_project_path
from src.core.timeutil import utc_now_iso
from src.data.manager import current_market
from src.strategy.ports import MarketEvent


def _dependency_versions(model_profile: str | None) -> dict[str, str]:
    packages = ["numpy", "pandas", "pyyaml"]
    if model_profile:
        packages.extend(["lightgbm", "xgboost", "torch", "scikit-learn"])
    versions = {}
    for package in packages:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = "not_installed"
    return versions


def ohlcv_digest(events: dict[str, list[MarketEvent]]) -> str:
    rows = {
        symbol: [[event.timestamp, event.open, event.high, event.low, event.close, event.volume] for event in values]
        for symbol, values in sorted(events.items())
    }
    return hashlib.sha256(json.dumps(rows, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def experiment_snapshot(
    resolution: dict[str, Any], payload: dict[str, Any], symbols: list[str], execution: dict[str, Any]
) -> dict[str, Any]:
    files = [
        "egs/config/strategies/execution_costs.yaml",
        "src/engine/backtest/engines.py",
        "src/engine/backtest/runner.py",
        "src/engine/backtest/experiments.py",
        "src/strategy/parameters.py",
        "src/strategy/parameter_profiles.py",
        "src/strategy/loader.py",
        "src/strategy/adapters.py",
    ]
    if resolution.get("model_profile"):
        files.extend(
            relative_project_path(path).as_posix() for path in (SOURCE_ROOT / "src/strategy/models").glob("*.py")
        )
        files.append("egs/config/models/model_strategies.yaml")
    files.extend(relative_project_path(path).as_posix() for path in (SOURCE_ROOT / "src/engine/execution").glob("*.py"))
    files.extend(
        ["src/data/backtest_history.py", "egs/config/strategies/backtest.yaml", "src/engine/backtest/capabilities.py"]
    )
    if payload.get("market") == "HK":
        files.extend(
            [
                "egs/config/data/hong_kong.yaml",
                "egs/config/data/hong_kong_calendar.yaml",
                "egs/config/strategies/hong_kong_execution.yaml",
                "src/data/hong_kong.py",
                "src/data/hong_kong_calendar.py",
            ]
        )
    return deepcopy(
        {
            "schema_version": 1,
            "resolved_at": utc_now_iso(),
            "strategy": {
                **resolution["strategy"],
                "entry": resolution["entry"],
                "source_sha256": hashlib.sha256(resolution["source"].encode("utf-8")).hexdigest(),
            },
            "profile": resolution["profile"],
            "profile_file": resolution["profile_file"],
            "model_profile": resolution["model_profile"],
            "layers": resolution["layers"],
            "resolved_params": resolution["resolved_params"],
            "run": {
                "engine": payload.get("engine"),
                "market": payload.get("market") or current_market(),
                "symbols": list(symbols),
                **({"pool_snapshot": payload["pool_snapshot"]} if payload.get("pool_snapshot") else {}),
                **(
                    {"_workbench_snapshot": payload["_workbench_snapshot"]}
                    if payload.get("_workbench_snapshot")
                    else {}
                ),
                "start_date": payload["start_date"],
                "end_date": payload["end_date"],
                "initial_capital": payload["initial_capital"],
                "commission_rate": payload["commission_rate"],
                **execution,
            },
            "runtime": {
                "python": platform.python_version(),
                "app_version": get_settings().version,
                "dependencies": _dependency_versions(resolution.get("model_profile")),
            },
            "code_sha256": {
                name: hashlib.sha256(project_file(name).read_bytes()).hexdigest() for name in sorted(files)
            },
            "data": {"mode": get_settings().data_mode, "market": payload.get("market") or current_market()},
        }
    )


def complete_snapshot(snapshot: dict[str, Any], metrics: dict[str, Any], curve: dict[str, Any]) -> None:
    dates = list(curve.get("dates") or [])
    snapshot["data"].update(
        {
            "source": metrics.get("data_source"),
            "fingerprint": metrics.get("data_fingerprint"),
            "fingerprint_scope": "normalized_ohlcv" if metrics.get("data_fingerprint") else None,
            "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
            "equity_points": len(dates),
            "bars_by_symbol": metrics.get("bars_by_symbol"),
            "date_coverage": metrics.get("date_coverage"),
        }
    )
