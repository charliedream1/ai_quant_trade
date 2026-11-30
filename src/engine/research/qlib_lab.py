"""Prepare trusted Qlib experiment recipes using registered local data."""

import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from src.core.config import get_settings
from src.core.paths import PROJECT_ROOT
from src.core.research_periods import research_periods
from src.engine.backtest.pools import WORKFLOW_POOL_SOURCE

from .qlib_pool_selection import prediction_symbols, selected_instruments
from .qlib_signal import interpreter
from .qlib_workflow import QlibWorkflowService


def lab_settings():
    base = PROJECT_ROOT / "egs/config/models"
    config = yaml.safe_load((base / "qlib_lab.yaml").read_text(encoding="utf-8"))
    local = base / "qlib.yaml"
    if local.is_file():
        profile = yaml.safe_load(local.read_text(encoding="utf-8")) or {}
        config["datasets"].update(profile.get("datasets") or {})
        if profile.get("provider_uri"):
            config["datasets"].setdefault("default", profile)
    saved = get_settings().data_dir / "qlib" / "datasets"
    for path in saved.glob("*.yaml"):
        config["datasets"][path.stem] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return config


def _dataset(profile):
    directory = Path(profile["provider_uri"]).expanduser()
    if not directory.is_absolute():
        directory = PROJECT_ROOT / directory
    if not (directory / "calendars/day.txt").is_file() or not (directory / "features").is_dir():
        raise ValueError("Qlib 数据目录缺少日历或特征数据")
    return directory


def dataset_scope(dataset):
    config = lab_settings()
    profile = config["datasets"].get(dataset)
    if not profile:
        raise ValueError("请选择已登记的数据集")
    directory = _dataset(profile)
    calendar = [
        date.fromisoformat(line.strip()).isoformat()
        for line in (directory / "calendars/day.txt").read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if len(calendar) < 4 or calendar != sorted(set(calendar)):
        raise ValueError("Qlib 日历应包含至少四个按日期排序的交易日")
    pools = sorted(item.stem for item in (directory / "instruments").glob("*.txt"))
    if not pools:
        raise ValueError("该数据集没有可选股票池")
    train_ratio, validation_ratio, _ = config["split_fractions"]
    train_count = min(len(calendar) - 3, max(1, int(len(calendar) * train_ratio)))
    valid_stop = min(len(calendar) - 2, max(train_count + 1, int(len(calendar) * (train_ratio + validation_ratio))))
    suggestion = (
        calendar[0],
        calendar[train_count - 1],
        calendar[train_count],
        calendar[valid_stop - 1],
        calendar[valid_stop],
        calendar[-2],
    )
    return profile, pools, calendar, suggestion


def register_dataset(label, provider, market, benchmark, region):
    profile = {
        "label": (label or "").strip(),
        "provider_uri": (provider or "").strip(),
        "market": (market or "").strip(),
        "benchmark": (benchmark or "").strip(),
        "region": region,
    }
    if not all(profile.values()) or region not in {"cn", "us"}:
        raise ValueError("请填写名称、数据目录、股票池和基准")
    directory = _dataset(profile).resolve()
    roots = (PROJECT_ROOT.resolve(), get_settings().data_dir.resolve())
    if not any(directory.is_relative_to(root) for root in roots):
        raise ValueError("外部数据目录请通过本地 Qlib 配置登记")
    markets = directory / "instruments"
    if profile["market"] != "all" and not any(path.stem == profile["market"] for path in markets.glob("*.txt")):
        raise ValueError("该数据集中没有所选股票池")
    profile["provider_uri"] = str(directory)
    target = get_settings().data_dir / "qlib" / "datasets"
    target.mkdir(parents=True, exist_ok=True)
    identifier = uuid4().hex
    pending = target / f"{identifier}.pending"
    pending.write_text(yaml.safe_dump(profile, allow_unicode=True), encoding="utf-8")
    pending.replace(target / f"{identifier}.yaml")
    return identifier


def _recipe(values, model, strategy, config, profile):
    start, train_end, valid_start, valid_end, test_start, test_end = values
    handler = {
        "start_time": start,
        "end_time": test_end,
        "fit_start_time": start,
        "fit_end_time": train_end,
        "instruments": profile.get("instruments", profile["market"]),
    }
    model_profile: dict[str, Any] = next(
        (row for row in config["models"].values() if row["class"] == model["class"]), {}
    )
    if model_profile.get("infer_processors"):
        handler["infer_processors"] = model_profile["infer_processors"]
    port = {
        "strategy": strategy,
        "backtest": {
            **config["backtest"],
            "start_time": test_start,
            "end_time": test_end,
            "benchmark": profile["benchmark"],
        },
    }
    return {
        "qlib_init": {"provider_uri": str(_dataset(profile)), "region": profile.get("region", "cn")},
        "task": {
            "model": model,
            "dataset": {
                "class": "DatasetH",
                "module_path": "qlib.data.dataset",
                "kwargs": {
                    "handler": {"class": "Alpha158", "module_path": "qlib.contrib.data.handler", "kwargs": handler},
                    "segments": {
                        "train": [start, train_end],
                        "valid": [valid_start, valid_end],
                        "test": [test_start, test_end],
                    },
                },
            },
            "record": [
                {
                    "class": "SignalRecord",
                    "module_path": "qlib.workflow.record_temp",
                    "kwargs": {"model": "<MODEL>", "dataset": "<DATASET>"},
                },
                {"class": "SigAnaRecord", "module_path": "qlib.workflow.record_temp"},
                {"class": "PortAnaRecord", "module_path": "qlib.workflow.record_temp", "kwargs": {"config": port}},
            ],
        },
    }


def launch_experiment(dataset, model, strategy, dates, benchmark):
    config = lab_settings()
    profile = dict(config["datasets"].get(dataset) or {})
    if not profile or model not in config["models"] or strategy not in config["strategies"]:
        raise ValueError("请选择已登记的数据集、模型和策略")
    if benchmark:
        profile["benchmark"] = benchmark.strip()
    if not profile.get("market") or not profile.get("benchmark"):
        raise ValueError("请为数据集配置股票池与基准")
    values = [date.fromisoformat(str(value).strip()).isoformat() for value in dates]
    start, train_end, valid_start, valid_end, test_start, test_end = values
    if not start <= train_end < valid_start <= valid_end < test_start <= test_end:
        raise ValueError("训练、验证和回测日期必须按顺序且互不重叠")
    options = [_options(item) for item in (config["models"][model], config["strategies"][strategy])]
    model_options, strategy_options = options
    calendar = dataset_scope(dataset)[2]
    _check_backtest_calendar(test_end, calendar)
    values = _purged_dates(values, calendar, config["supervised_label_horizon"])
    recipe = _recipe(values, model_options, strategy_options, config, profile)
    return _launch(recipe, "backtest", phase="combined")


def _options(item):
    return {key: value for key, value in item.items() if key in {"class", "module_path", "kwargs"}}


def model_catalog():
    models = lab_settings()["models"]
    modules = sorted({"qlib", *(key for row in models.values() for key in row.get("requires", ()))})
    try:
        probe = subprocess.run(
            [
                str(interpreter()),
                "-B",
                "-c",
                "import importlib.util,json,sys; print(json.dumps([m for m in sys.argv[1:] if importlib.util.find_spec(m)]))",
                *modules,
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        available = set(json.loads(probe.stdout))
    except (OSError, ValueError, subprocess.SubprocessError):
        available = set()
    return [
        (
            key,
            row["label"],
            sorted(set(row.get("requires", ())) - available) + (["pyqlib"] if "qlib" not in available else []),
        )
        for key, row in models.items()
    ]


def _checked_scope(dataset, pool, periods):
    profile, pools, calendar, _ = dataset_scope(dataset)
    pool = pool or profile["market"]
    if pool not in pools:
        raise ValueError("该数据集中没有所选股票池")
    if any(
        first < calendar[0] or last > calendar[-1] or not any(first <= day <= last for day in calendar)
        for first, last in periods.values()
    ):
        raise ValueError("每个区间都必须在数据集覆盖内并包含交易日")
    directory = _dataset(profile)
    inventory = hashlib.sha256()
    for path in (directory / "calendars/day.txt", directory / "instruments" / f"{pool}.txt"):
        inventory.update(path.read_bytes())
    info = {
        "dataset_id": dataset,
        "region": profile.get("region", "cn"),
        "market": pool,
        "calendar_and_pool_sha256": inventory.hexdigest(),
        "benchmark": profile["benchmark"],
    }
    return {**profile, "market": pool}, calendar, info


def _purged_dates(values, calendar, horizon):
    periods = research_periods(values)
    result: list[str] = []
    for phase, (first, last) in periods.items():
        if phase != "test":
            days = [day for day in calendar if first <= day <= last]
            if len(days) <= horizon:
                raise ValueError("训练和验证区间须包含足够的已成熟标签")
            last = days[-horizon - 1]
        result.extend((first, last))
    return result


def _signal_recipe(profile, study, first, last):
    return {
        "qlib_init": {"provider_uri": str(_dataset(profile)), "region": profile.get("region", "cn")},
        "signal_recipe": {
            "pool": profile["market"],
            "instruments": profile.get("instruments"),
            "benchmark": profile["benchmark"],
            "signal": study,
            "start": first,
            "end": last,
        },
    }


def launch_training(dataset, model, dates, pool=None, pool_snapshot=None):
    config = lab_settings()
    study = config["signal_profiles"].get(model, {})
    if model not in config["models"] and study.get("kind") != "reinforcement":
        raise ValueError("请选择已登记的数据集和模型")
    periods = research_periods(dates)
    profile, calendar, scope = _checked_scope(dataset, pool, periods)
    instruments = selected_instruments(pool_snapshot, profile, dataset, periods["train"][0], _dataset(profile))
    if instruments:
        profile["instruments"] = instruments
        scope["pool_snapshot"] = pool_snapshot
    test_start, test_end = periods["test"]
    if study:
        recipe = _signal_recipe(profile, study, periods["train"][0], test_end)
        exchange = config["backtest"]["exchange_kwargs"]
        recipe["signal_recipe"].update(
            periods=periods,
            switch_cost=(exchange["open_cost"] + exchange["close_cost"]) / 2,
        )
        family = "reinforcement"
    else:
        missing = next(missing for key, _, missing in model_catalog() if key == model)
        if missing:
            raise ValueError("Qlib 独立环境缺少依赖 " + ", ".join(missing))
        values = _purged_dates(dates, calendar, config["supervised_label_horizon"])
        recipe = _recipe(values, _options(config["models"][model]), {}, config, profile)
        recipe["task"]["record"] = recipe["task"]["record"][:2]
        family = "deep_learning" if model == "mlp" else "machine_learning"
    recipe["lab_phase"] = "training"
    return _launch(
        recipe,
        "workflow",
        phase="training",
        model=model,
        family=family,
        periods=periods,
        signal_start=test_start,
        signal_end=test_end,
        **scope,
    )


def _check_backtest_calendar(last, calendar):
    if last >= calendar[-1]:
        raise ValueError(f"Qlib 回测结束日期后需要一个已登记交易日。当前最晚可回测至 {calendar[-2]}。")


def _portfolio(
    config,
    strategy,
    benchmark,
    first,
    last,
    open_bps=None,
    close_bps=None,
    minimum_fee=None,
    slippage_bps=None,
    participation_pct=None,
    liquidity_window=None,
    fill_price=None,
    capital=None,
):
    if strategy not in config["strategies"] or not benchmark.strip():
        raise ValueError("请选择组合策略并指定基准")
    costs = dict(config["backtest"]["exchange_kwargs"])
    for key, override in (("open_cost", open_bps), ("close_cost", close_bps)):
        if override is not None:
            if not 0 <= override <= config["max_fee_bps"]:
                raise ValueError("手续费基点超出允许范围")
            costs[key] = override / 10_000
    defaults = config["execution"]
    slippage_bps = defaults["slippage_bps"] if slippage_bps is None else slippage_bps
    participation_pct = defaults["max_participation_pct"] if participation_pct is None else participation_pct
    liquidity_window = defaults["liquidity_window"] if liquidity_window is None else liquidity_window
    fill_price = fill_price or costs["deal_price"]
    if not 0 <= slippage_bps <= config["max_fee_bps"] or not 0 <= participation_pct <= 100:
        raise ValueError("滑点或最大成交参与率超出允许范围")
    if not 1 <= liquidity_window <= 252 or int(liquidity_window) != liquidity_window:
        raise ValueError("量能窗口须为 1 至 252 个交易日")
    if minimum_fee is not None:
        if not 0 <= minimum_fee < float("inf"):
            raise ValueError("最低费用须为非负有限金额")
        costs["min_cost"] = minimum_fee
    if fill_price not in {"open", "close"}:
        raise ValueError("请选择开盘价或收盘价撮合")
    if fill_price == "open":
        threshold = costs["limit_threshold"]
        open_change = "$open/Ref($close,1)-1"
        valid = "And(Gt($open,0),Gt(Ref($close,1),0))"
        costs["limit_threshold"] = [
            f"Or(Not({valid}),Ge({open_change},{threshold}))",
            f"Or(Not({valid}),Le({open_change},-{threshold}))",
        ]
    ratio = slippage_bps / 10_000
    if ratio:
        costs["deal_price"] = [f"${fill_price}*{1 + ratio:.10g}", f"${fill_price}*{1 - ratio:.10g}"]
    else:
        costs["deal_price"] = fill_price
    if participation_pct:
        maximum = participation_pct / 100
        capacity = f"Ref(Mean($volume,{int(liquidity_window)}),1)*{maximum:.10g}"
        costs["volume_threshold"] = {"all": ["cum", f"If(Gt({capacity},0),{capacity},0)"]}
    return {
        "strategy": _options(config["strategies"][strategy]),
        "backtest": {
            **config["backtest"],
            **({"account": capital} if capital is not None else {}),
            "exchange_kwargs": costs,
            "start_time": first,
            "end_time": last,
            "benchmark": benchmark.strip(),
        },
    }


def launch_rule_backtest(
    dataset,
    pool,
    rule,
    strategy,
    first,
    last,
    benchmark="",
    open_bps=None,
    close_bps=None,
    pool_snapshot=None,
    **execution_options,
):
    config = lab_settings()
    study = config["signal_profiles"].get(rule, {})
    if study.get("kind") != "rule":
        raise ValueError("请选择统计信号")
    first, last = (date.fromisoformat(str(value)).isoformat() for value in (first, last))
    if first > last:
        raise ValueError("回测结束日期必须晚于或等于开始日期")
    profile, calendar, scope = _checked_scope(dataset, pool, {"test": (first, last)})
    _check_backtest_calendar(last, calendar)
    instruments = selected_instruments(pool_snapshot, profile, dataset, first, _dataset(profile))
    if instruments:
        profile["instruments"] = instruments
        scope["pool_snapshot"] = pool_snapshot
    prior = max((day for day in calendar if day < first), default=first)
    recipe = _signal_recipe(profile, study, prior, last)
    scope["benchmark"] = (benchmark or scope["benchmark"]).strip()
    portfolio = _portfolio(config, strategy, scope["benchmark"], first, last, open_bps, close_bps, **execution_options)
    if instruments and pool_snapshot["source"] == WORKFLOW_POOL_SOURCE:
        portfolio["backtest"]["exchange_kwargs"]["codes"] = list(instruments)
    recipe.update(lab_phase="backtest", portfolio=portfolio)
    return _launch(
        recipe,
        "backtest",
        phase="backtest",
        family="rule",
        signal_profile=rule,
        strategy=strategy,
        strategy_label=config["strategies"][strategy]["label"],
        signal_start=first,
        signal_end=last,
        costs=portfolio["backtest"]["exchange_kwargs"],
        **scope,
    )


def launch_backtest(
    training_id, strategy, start, end, benchmark, open_bps=None, close_bps=None, pool_snapshot=None, **execution_options
):
    config = lab_settings()
    if not training_id or strategy not in config["strategies"]:
        raise ValueError("请选择已完成的训练记录及回测策略")
    row = QlibWorkflowService().detail(int(training_id))
    params = row["params"]
    if row["status"] != "finished" or params.get("lab_phase") != "training":
        raise ValueError("只有已完成的训练记录可用于回测")
    if params.get("family") == "reinforcement" and strategy != "positive_rank":
        raise ValueError("Q-learning 信号须使用正分排名组合，以保留零分时的现金动作")
    if params.get("family") == "reinforcement" and execution_options.get("fill_price") == "open":
        raise ValueError("Q-learning 信号使用下一交易日收盘成交假设")
    root = get_settings().data_dir.resolve() / "qlib" / "experiments"
    folder = Path(params["artifact_dir"]).resolve()
    if folder.parent != root or folder.name != params["experiment_name"]:
        raise ValueError("训练产物位于实验目录之外")
    signal = (folder / "predictions.csv").resolve()
    stamp = (folder / "predictions.sha256").resolve()
    if (
        signal.parent != folder
        or stamp.parent != folder
        or not signal.is_file()
        or not stamp.is_file()
        or hashlib.sha256(signal.read_bytes()).hexdigest() != stamp.read_text(encoding="ascii")
    ):
        raise ValueError("训练信号缺失或校验失败")
    first = date.fromisoformat(start or params["signal_start"]).isoformat()
    last = date.fromisoformat(end or params["signal_end"]).isoformat()
    if not params["signal_start"] <= first <= last <= params["signal_end"]:
        raise ValueError("回测区间必须落在该训练记录的信号区间内")
    source = yaml.safe_load((folder / "experiment.yaml").read_text(encoding="utf-8"))
    if params.get("dataset_id"):
        profile, calendar, current = _checked_scope(params["dataset_id"], params["market"], {"test": (first, last)})
        _check_backtest_calendar(last, calendar)
        original = Path(source["qlib_init"]["provider_uri"]).resolve()
        if (
            current["calendar_and_pool_sha256"] != params["calendar_and_pool_sha256"]
            or _dataset(profile).resolve() != original
        ):
            raise ValueError("训练后数据集位置、日历或股票池已变化，请重新训练")
    recipe = {
        "lab_phase": "backtest",
        "qlib_init": source["qlib_init"],
        "predictions": str(signal),
        "prediction_digest": stamp.read_text(encoding="ascii"),
        "portfolio": _portfolio(
            config, strategy, benchmark or params["benchmark"], first, last, open_bps, close_bps, **execution_options
        ),
    }
    scope = {
        key: params[key]
        for key in ("dataset_id", "region", "market", "family", "model", "calendar_and_pool_sha256")
        if key in params
    }
    if pool_snapshot:
        from src.engine.backtest.pools import verified_pool

        verified_pool(pool_snapshot, str(params.get("region", "cn")).upper(), first)
        if pool_snapshot.get("training_id") != int(training_id) or set(pool_snapshot["symbols"]) - set(
            prediction_symbols(signal, first, last)
        ):
            raise ValueError("勾选证券不在所选训练记录的有效信号范围内")
        recipe["prediction_symbols"] = pool_snapshot["symbols"]
        scope["pool_snapshot"] = pool_snapshot
    elif params.get("pool_snapshot"):
        scope["pool_snapshot"] = params["pool_snapshot"]
    selection = scope.get("pool_snapshot")
    if selection and selection["source"] == WORKFLOW_POOL_SOURCE:
        recipe["portfolio"]["backtest"]["exchange_kwargs"]["codes"] = selection["symbols"]
    return _launch(
        recipe,
        "backtest",
        phase="backtest",
        training_id=int(training_id),
        strategy=strategy,
        strategy_label=config["strategies"][strategy]["label"],
        signal_start=first,
        signal_end=last,
        benchmark=recipe["portfolio"]["backtest"]["benchmark"],
        costs=recipe["portfolio"]["backtest"]["exchange_kwargs"],
        **scope,
    )


def _launch(recipe, run_type, *, phase, **parameters):
    folder = get_settings().data_dir.resolve() / "qlib" / "experiments" / uuid4().hex
    folder.mkdir(parents=True)
    filename = folder / "experiment.yaml"
    filename.write_text(yaml.safe_dump(recipe, sort_keys=False), encoding="utf-8")
    return QlibWorkflowService().create_run(
        {
            "run_type": run_type,
            "workflow_path": str(filename),
            "provider_uri": recipe["qlib_init"]["provider_uri"],
            "params": {
                "experiment_name": folder.name,
                "artifact_dir": str(folder),
                "guided": True,
                "lab_phase": phase,
                **parameters,
            },
        },
        background=True,
    )
