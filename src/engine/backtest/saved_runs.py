"""Read comparison inputs from existing database and filesystem run archives."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.core.repository import Repository, json_loads
from src.engine.research.qlib_workflow import QlibWorkflowService
from src.strategy.composition.store import PipelineStore

from .config import backtest_config
from .runner import BacktestRunner


@dataclass(frozen=True)
class SavedRun:
    label: str
    market: str
    version: str
    engine: str
    scope: dict[str, Any]
    metrics: dict[str, Any]
    curve: dict[str, Any]
    benchmark_label: str = ""


def _backtest_meta(task):
    snapshot = task.get("parameter_snapshot") or {}
    strategy = snapshot.get("strategy") or {}
    run = snapshot.get("run") or {}
    name = strategy.get("name") or f"策略 #{task['strategy_id']}"
    version = str(strategy.get("version") or "—")
    return name, version, run.get("market") or (snapshot.get("data") or {}).get("market"), run


def _qlib_files(info, filename):
    root = get_settings().data_dir.resolve() / "qlib" / "experiments"
    folder = Path(info.get("artifact_dir") or root).resolve()
    file = (folder / filename).resolve()
    if folder.parent == root and folder.name == info.get("experiment_name") and file.parent == folder:
        return file if file.is_file() else None
    return None


def saved_run_choices(market: str, page: int) -> list[tuple[str, str]]:
    limit = backtest_config()["comparison"]["catalog_size"]
    repo = Repository()
    store = PipelineStore(repo)
    choices = []
    for task in BacktestRunner(repo).list(status="finished", page=page, page_size=limit)["items"]:
        name, version, scope_market, _ = _backtest_meta(task)
        if not scope_market or scope_market == market:
            label = f"回测 #{task['id']} · {name} · v{version} · {task['start_date']} ~ {task['end_date']}"
            choices.append((label, f"backtest:{task['id']}"))
    rows = repo.db.query(
        """SELECT r.id, r.request, p.name, v.version FROM strategy_pipeline_runs r
           JOIN strategy_pipeline_versions v ON v.id=r.version_id
           JOIN strategy_pipelines p ON p.id=v.pipeline_id
           WHERE r.status=? AND json_extract(r.request,'$.market')=?
             AND json_extract(r.request,'$.mode') IN ('backtest','replay')
           ORDER BY r.created_at DESC,r.id DESC LIMIT ? OFFSET ?""",
        ("finished", market, limit, (page - 1) * limit),
    )
    for row in rows:
        request = json_loads(row["request"], {})
        if store.directory(row["id"]).is_dir():
            label = f"工坊 {row['id'][:8]} · {row['name']} · v{row['version']} · {request['start_date']} ~ {request['end_date']}"
            choices.append((label, f"workshop:{row['id']}"))
    rows = repo.db.query(
        """SELECT id, params FROM qlib_runs WHERE status=?
           AND UPPER(json_extract(params,'$.region'))=?
           AND json_extract(params,'$.lab_phase')='backtest'
           ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?""",
        ("finished", market, limit, (page - 1) * limit),
    )
    for row in rows:
        info = json_loads(row["params"], {})
        if _qlib_files(info, "equity.csv"):
            label = f"Qlib #{row['id']} · {info.get('strategy_label', '组合')} · {info['signal_start']} ~ {info['signal_end']}"
            choices.append((label, f"qlib:{row['id']}"))
    return choices


def _load_workshop(identifier):
    store = PipelineStore()
    task = store.run(identifier)
    request = task["request"]
    if task["status"] != "finished" or request["mode"] not in {"backtest", "replay"}:
        raise ValueError("请选择已完成的工坊回测")
    result = task["result"]
    row = store.repo.get("strategy_pipeline_versions", task["version_id"])
    name = store.repo.get("strategy_pipelines", row["pipeline_id"])["name"]
    label = f"工坊 {identifier[:8]} · {name}"
    metrics = result["metrics"]
    scope = result.get("experiment_scope") or request
    return SavedRun(
        label,
        scope.get("market", ""),
        str(row["version"]),
        "composition",
        scope,
        metrics,
        result["curve"],
        metrics.get("benchmark_label", ""),
    )


def _load_qlib(identifier):
    task = QlibWorkflowService().detail(int(identifier))
    info = task["params"]
    path = _qlib_files(info, "equity.csv")
    if task["status"] != "finished" or info.get("lab_phase") != "backtest" or not path:
        raise ValueError("请选择具有净值数据的已完成 Qlib 回测")
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    curve = {
        "dates": [row["date"] for row in rows],
        "equity": [float(row["equity"]) for row in rows],
        "benchmark": [float(row["benchmark_equity"]) for row in rows],
    }
    metrics = dict(task["portfolio_metrics"])
    if summary := _qlib_files(info, "attribution.csv"):
        with summary.open(encoding="utf-8", newline="") as file:
            metrics.update((row["measure"], float(row["value"])) for row in csv.DictReader(file))
    version = f"训练 #{info['training_id']}" if info.get("training_id") else str(info.get("signal_profile", "—"))
    scope = {
        "start_date": info["signal_start"],
        "end_date": info["signal_end"],
        "universe": info.get("market"),
        "costs": info.get("costs"),
        "pool_snapshot": info.get("pool_snapshot"),
    }
    return SavedRun(
        f"Qlib #{identifier} · {info.get('strategy_label', '组合')}",
        info["region"].upper(),
        version,
        "qlib",
        scope,
        metrics,
        curve,
        info.get("benchmark", ""),
    )


def load_saved_run(key: str) -> SavedRun:
    family, _, identifier = key.partition(":")
    if family == "workshop":
        return _load_workshop(identifier)
    if family == "qlib":
        return _load_qlib(identifier)
    if family != "backtest":
        raise ValueError("回测结果标识无效")
    runner = BacktestRunner()
    task = runner.detail(int(identifier))
    if task["status"] != "finished":
        raise ValueError("请选择已完成的回测")
    name, version, market, run = _backtest_meta(task)
    snapshot = task.get("parameter_snapshot") or {}
    scope = {
        **run,
        "symbols": task.get("symbols", []),
        "start_date": task["start_date"],
        "end_date": task["end_date"],
        "parameters": snapshot.get("resolved_params") or task.get("params", {}),
    }
    # Some historic records retain no market in their parameters.
    metrics = runner.performance(int(identifier))
    return SavedRun(
        f"回测 #{identifier} · {name}",
        market or "",
        version,
        task["engine"],
        scope,
        metrics,
        runner.equity_curve(int(identifier)),
        task.get("benchmark") or "",
    )
