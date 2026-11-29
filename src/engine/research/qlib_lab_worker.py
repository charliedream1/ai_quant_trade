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


class PortfolioFromSignal(PortAnaRecord):
    """Portfolio evaluation consumes saved predictions without label artifacts."""

    depend_cls = None


def main():
    recipe, experiment = sys.argv[1:]
    config = yaml.safe_load(Path(recipe).read_text(encoding="utf-8"))
    phase = config.get("lab_phase")
    if phase == "backtest":
        qlib.init(**config["qlib_init"])
        path = Path(config["predictions"]).resolve()
        if path.parent.parent != Path.cwd().resolve().parent:
            raise ValueError("Prediction artifact is outside the experiment directory")
        if hashlib.sha256(path.read_bytes()).hexdigest() != config["prediction_digest"]:
            raise ValueError("Prediction artifact failed integrity check")
        signal = pd.read_csv(path, parse_dates=["datetime"]).set_index(["datetime", "instrument"]).sort_index()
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
        prediction = Path("predictions.csv")
        recorder.load_object("pred.pkl").to_csv(prediction)
        Path("predictions.sha256").write_text(hashlib.sha256(prediction.read_bytes()).hexdigest(), encoding="ascii")
        return
    report = recorder.load_object("portfolio_analysis/report_normal_1day.pkl")
    equity = (1 + report["return"] - report["cost"]).cumprod()
    drawdown = equity / equity.cummax().clip(lower=1) - 1
    curve = equity.rename("equity").to_frame().assign(drawdown=drawdown, turnover=report["turnover"])
    curve.index.name = "date"
    curve.to_csv("equity.csv")


if __name__ == "__main__":
    main()
