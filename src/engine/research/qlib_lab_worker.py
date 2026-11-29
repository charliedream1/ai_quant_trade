"""Run a generated Qlib recipe and export the experiment results."""

import hashlib
import json
import math
import sys
from pathlib import Path

import pandas as pd
import qlib  # type: ignore[import-not-found]
import yaml
from qlib.cli.run import workflow  # type: ignore[import-not-found]
from qlib.workflow import R  # type: ignore[import-not-found]
from qlib.workflow.record_temp import PortAnaRecord  # type: ignore[import-not-found]

from src.engine.research.qlib_attribution import portfolio_attribution
from src.engine.research.qlib_rule_signals import build_signals


class PortfolioFromSignal(PortAnaRecord):
    """Portfolio evaluation consumes saved predictions without label artifacts."""

    depend_cls = None


def read_signals(config):
    path = Path(config["predictions"]).resolve()
    if path.parent.parent != Path.cwd().resolve().parent:
        raise ValueError("Prediction artifact is outside the experiment directory")
    if hashlib.sha256(path.read_bytes()).hexdigest() != config["prediction_digest"]:
        raise ValueError("Prediction artifact failed integrity check")
    frame = pd.read_csv(path, parse_dates=["datetime"])
    if config.get("prediction_symbols"):
        frame = frame[frame["instrument"].isin(config["prediction_symbols"])]
    return frame.set_index(["datetime", "instrument"]).sort_index()


def save_predictions(signal):
    if signal.empty or not signal["score"].notna().any():
        raise ValueError("The selected interval produced no usable predictions")
    path = Path("predictions.csv")
    signal.to_csv(path)
    Path("predictions.sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest(), encoding="ascii")


def main():
    recipe, experiment = sys.argv[1:]
    config = yaml.safe_load(Path(recipe).read_text(encoding="utf-8"))
    phase = config.get("lab_phase")
    if "signal_recipe" in config:
        qlib.init(**config["qlib_init"])
        signal, policy = build_signals(config["signal_recipe"])
        save_predictions(signal)
        if phase == "training":
            Path("policy.json").write_text(json.dumps(policy, allow_nan=False), encoding="utf-8")
            return
    elif phase == "backtest":
        qlib.init(**config["qlib_init"])
        signal = read_signals(config)
    if phase == "backtest":
        exchange = config["portfolio"]["backtest"]["exchange_kwargs"]
        if isinstance(exchange.get("volume_threshold"), dict):
            exchange["volume_threshold"] = {key: tuple(rule) for key, rule in exchange["volume_threshold"].items()}
        if isinstance(exchange.get("limit_threshold"), list):
            exchange["limit_threshold"] = tuple(exchange["limit_threshold"])
        with R.start(experiment_name=experiment):
            recorder = R.get_recorder()
            recorder.save_objects(artifact_path=PortfolioFromSignal.artifact_path, **{"pred.pkl": signal})
            PortfolioFromSignal(recorder, config["portfolio"]).generate()
    else:
        workflow(recipe, experiment_name=experiment)
    recorders = R.get_exp(experiment_name=experiment).list_recorders()
    if len(recorders) != 1:
        raise ValueError("Expected one recorder in the isolated experiment")
    recorder = next(iter(recorders.values()))
    metrics = {
        key: value
        for key, value in recorder.list_metrics().items()
        if isinstance(value, (int, float)) and math.isfinite(value)
    }
    Path("metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    if phase == "training":
        save_predictions(recorder.load_object("pred.pkl"))
        return
    report = recorder.load_object("portfolio_analysis/report_normal_1day.pkl")
    summary, daily = portfolio_attribution(report)
    positions = recorder.load_object("portfolio_analysis/positions_normal_1day.pkl")
    exposure = {
        pd.Timestamp(day): sum(position.get_stock_weight_dict().values()) for day, position in positions.items()
    }
    daily["exposure"] = daily.index.map(exposure)
    summary.to_csv("attribution.csv", index=False)
    daily.to_csv("equity.csv")


if __name__ == "__main__":
    main()
