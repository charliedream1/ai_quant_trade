"""Prepare trusted Qlib experiment recipes using registered local data."""

import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path
from uuid import uuid4

import yaml

from src.core.config import get_settings
from src.core.paths import PROJECT_ROOT
from src.core.research_periods import research_periods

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
    if len(calendar) < 3 or calendar != sorted(set(calendar)):
        raise ValueError("Qlib 日历应包含至少三个按日期排序的交易日")
    pools = sorted(item.stem for item in (directory / "instruments").glob("*.txt"))
    if not pools:
        raise ValueError("该数据集没有可选股票池")
    train_ratio, validation_ratio, _ = config["split_fractions"]
    train_count = min(len(calendar) - 2, max(1, int(len(calendar) * train_ratio)))
    valid_stop = min(len(calendar) - 1, max(train_count + 1, int(len(calendar) * (train_ratio + validation_ratio))))
    suggestion = (
        calendar[0],
        calendar[train_count - 1],
        calendar[train_count],
        calendar[valid_stop - 1],
        calendar[valid_stop],
        calendar[-1],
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
        "instruments": profile["market"],
    }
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


def launch_training(dataset, model, dates, pool=None):
    config = lab_settings()
    profile = dict(config["datasets"].get(dataset) or {})
    if not profile or model not in config["models"]:
        raise ValueError("请选择已登记的数据集和模型")
    missing = next(missing for key, _, missing in model_catalog() if key == model)
    if missing:
        raise ValueError("Qlib 独立环境缺少依赖 " + ", ".join(missing))
    _, pools, calendar, _ = dataset_scope(dataset)
    pool = pool or profile["market"]
    if pool not in pools:
        raise ValueError("该数据集中没有所选股票池")
    profile["market"] = pool
    periods = research_periods(dates)
    values = [bound for dates in periods.values() for bound in dates]
    if any(
        not any(first <= day <= last for day in calendar) or first < calendar[0] or last > calendar[-1]
        for first, last in periods.values()
    ):
        raise ValueError("每个区间都必须在数据集覆盖内并包含交易日")
    test_start, test_end = periods["test"]
    recipe = _recipe(values, _options(config["models"][model]), {}, config, profile)
    recipe["task"]["record"] = recipe["task"]["record"][:2]
    recipe["lab_phase"] = "training"
    return _launch(
        recipe,
        "workflow",
        phase="training",
        model=model,
        region=profile.get("region", "cn"),
        market=pool,
        periods=periods,
        benchmark=profile["benchmark"],
        signal_start=test_start,
        signal_end=test_end,
    )


def launch_backtest(training_id, strategy, start, end, benchmark):
    config = lab_settings()
    if not training_id or strategy not in config["strategies"]:
        raise ValueError("请选择已完成的训练记录及回测策略")
    row = QlibWorkflowService().detail(int(training_id))
    params = row["params"]
    if row["status"] != "finished" or params.get("lab_phase") != "training":
        raise ValueError("只有已完成的训练记录可用于回测")
    root = get_settings().data_dir.resolve() / "qlib" / "experiments"
    folder = Path(params["artifact_dir"]).resolve()
    if folder.parent != root or folder.name != params["experiment_name"]:
        raise ValueError("训练产物位于实验目录之外")
    signal = folder / "predictions.csv"
    stamp = folder / "predictions.sha256"
    if (
        not signal.is_file()
        or not stamp.is_file()
        or hashlib.sha256(signal.read_bytes()).hexdigest() != stamp.read_text(encoding="ascii")
    ):
        raise ValueError("训练信号缺失或校验失败")
    first = date.fromisoformat(start or params["signal_start"]).isoformat()
    last = date.fromisoformat(end or params["signal_end"]).isoformat()
    if not params["signal_start"] <= first <= last <= params["signal_end"]:
        raise ValueError("回测区间必须落在该训练记录的信号区间内")
    source = yaml.safe_load((folder / "experiment.yaml").read_text(encoding="utf-8"))
    recipe = {
        "lab_phase": "backtest",
        "qlib_init": source["qlib_init"],
        "predictions": str(signal),
        "prediction_digest": stamp.read_text(encoding="ascii"),
        "portfolio": {
            "strategy": _options(config["strategies"][strategy]),
            "backtest": {
                **config["backtest"],
                "start_time": first,
                "end_time": last,
                "benchmark": (benchmark or params["benchmark"]).strip(),
            },
        },
    }
    return _launch(
        recipe,
        "backtest",
        phase="backtest",
        training_id=int(training_id),
        strategy=strategy,
        strategy_label=config["strategies"][strategy]["label"],
        signal_start=first,
        signal_end=last,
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
