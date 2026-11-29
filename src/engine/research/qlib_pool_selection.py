"""Read registered Qlib membership intervals and apply selected instrument subsets."""

import csv
import re
from datetime import date
from pathlib import Path

import numpy as np

from src.core.config import get_settings
from src.engine.backtest.pools import (
    WORKFLOW_POOL_SOURCE,
    load_candidates,
    normalize_pool_symbols,
    pool_catalog,
    pool_settings,
    verified_pool,
)


def membership(directory, pool):
    result: dict[str, list[list[str]]] = {}
    root = (directory / "instruments").resolve()
    path = (root / f"{pool}.txt").resolve()
    if path.parent != root:
        raise ValueError("Qlib 股票池目录不合法")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for symbol, first, last in csv.reader(handle, delimiter="\t"):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", symbol):
                raise ValueError("Qlib 股票池含非法代码")
            if date.fromisoformat(first) > date.fromisoformat(last):
                raise ValueError("Qlib 成分日期区间不合法")
            result.setdefault(symbol.upper(), []).append([first, last])
    return result


def selected_instruments(snapshot, profile, dataset, before, directory):
    market = profile.get("region", "cn").upper()
    snapshot = verified_pool(snapshot, market, before)
    if not snapshot:
        return None
    if snapshot.get("dataset_id") != dataset or snapshot.get("native_pool") != profile["market"]:
        raise ValueError("Qlib 数据集或原生股票池已变化，请重新选择")
    current = membership(directory, profile["market"])
    if set(snapshot["symbols"]) - current.keys():
        raise ValueError("选中证券已不在该 Qlib 数据集股票池中")
    return {symbol: current[symbol] for symbol in snapshot["symbols"]}


def training_predictions(params):
    root = get_settings().data_dir.resolve() / "qlib" / "experiments"
    folder = Path(params["artifact_dir"]).resolve()
    path = (folder / "predictions.csv").resolve()
    if folder.parent != root or path.parent != folder or folder.name != params["experiment_name"]:
        raise ValueError("训练信号产物路径不合法")
    return path


def prediction_symbols(path, first, last):
    with path.open(encoding="utf-8", newline="") as handle:
        return sorted(
            {
                row["instrument"]
                for row in csv.DictReader(handle)
                if first <= row["datetime"][:10] <= last and row["score"]
            }
        )


def binary_field(directory, symbol, field):
    root = (directory / "features").resolve()
    path = (root / symbol.lower() / f"{field}.day.bin").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return 0, np.empty(0)
    data = np.fromfile(path, dtype="<f4")
    return (int(data[0]), data[1:]) if len(data) else (0, data)


def ranking_rows(directory, instruments, calendar, before, window):
    end = int(np.searchsorted(calendar, before))
    rows = {}
    for symbol, intervals in instruments.items():
        close_offset, closes = binary_field(directory, symbol, "close")
        amount_offset, amounts = binary_field(directory, symbol, "amount")
        volume_offset, volumes = binary_field(directory, symbol, "volume")
        rows[symbol] = [
            {
                "date": calendar[index],
                "close": float(closes[index - close_offset]),
                "amount": float(amounts[index - amount_offset]) if 0 <= index - amount_offset < len(amounts) else None,
                "volume": float(volumes[index - volume_offset]) if 0 <= index - volume_offset < len(volumes) else None,
            }
            for index in range(max(0, end - window - 1, close_offset), min(end, close_offset + len(closes)))
            if any(first <= calendar[index] <= last for first, last in intervals)
        ]
    return rows


def qlib_context(dataset=None, pool=None, before=None, training_id=None, last=None):
    from .qlib_lab import _dataset, dataset_scope
    from .qlib_workflow import QlibWorkflowService

    params = QlibWorkflowService().detail(int(training_id))["params"] if training_id else {}
    dataset, pool = params.get("dataset_id", dataset), params.get("market", pool)
    context = {
        "dataset_id": dataset,
        "native_pool": pool,
        "training_id": int(training_id) if training_id else None,
        "market": str(params.get("region", "cn")).upper(),
        "before": before or params.get("signal_start"),
        "last": last or params.get("signal_end"),
    }
    if not dataset:
        return context
    profile, pools, calendar, _ = dataset_scope(dataset)
    if pool and pool not in pools:
        raise ValueError("请选择当前数据集的股票池")
    return {
        **context,
        "native_pool": pool or profile["market"],
        "market": profile.get("region", "cn").upper(),
        "directory": _dataset(profile),
        "calendar": calendar,
    }


def qlib_catalog(context):
    if not context["dataset_id"] and not context["training_id"]:
        return []
    options = [("训练信号覆盖" if context["training_id"] else "原生数据集股票池", "native")]
    if context.get("directory"):
        options.extend(option for option in pool_catalog(context["market"]) if not option[1].startswith("index:"))
    else:
        options.append((pool_settings()[WORKFLOW_POOL_SOURCE]["label"], WORKFLOW_POOL_SOURCE))
    return options


def qlib_candidates(context, source):
    from .qlib_workflow import QlibWorkflowService

    instruments = membership(context["directory"], context["native_pool"]) if context.get("directory") else {}
    if context["training_id"]:
        params = QlibWorkflowService().detail(context["training_id"])["params"]
        symbols = prediction_symbols(training_predictions(params), context["before"], context["last"])
    else:
        symbols = list(instruments)
    evidence = {key: context[key] for key in ("dataset_id", "native_pool", "training_id")}
    if source == "native":
        rows = [(symbol, symbol) for symbol in symbols]
    elif source == WORKFLOW_POOL_SOURCE:
        if not context["training_id"] and context["before"]:
            start = context["before"]
            symbols = [
                symbol for symbol in symbols if any(first <= start <= last for first, last in instruments[symbol])
            ]
        limit = pool_settings()[WORKFLOW_POOL_SOURCE]["native_limit"]
        rows = [(symbol, symbol) for symbol in sorted(symbols)[:limit]]
        evidence["purpose"] = "workflow_validation"
    else:
        candidate = load_candidates(context["market"], source, context["before"])
        names = dict(candidate["rows"])
        rows = [
            (symbol, names[plain])
            for symbol in symbols
            if (plain := normalize_pool_symbols([symbol], context["market"])[0]) in names
        ]
        evidence.update(candidate["evidence"])
    if not rows:
        raise ValueError("该来源没有落在当前数据或信号覆盖内的证券")
    return {
        "market": context["market"],
        "source": source,
        "before": context["before"],
        "rows": rows,
        "evidence": evidence,
    }


def qlib_rank_history(context, candidate, before, window):
    if not context.get("directory"):
        raise ValueError("此训练记录缺少已登记数据集，请直接勾选信号覆盖的证券")
    directory = context["directory"]
    symbols = {symbol for symbol, _ in candidate["rows"]}
    intervals = {
        symbol: spans for symbol, spans in membership(directory, context["native_pool"]).items() if symbol in symbols
    }
    return ranking_rows(directory, intervals, context["calendar"], before, window), f"qlib:{context['dataset_id']}"
