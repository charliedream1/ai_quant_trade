"""Fit bounded estimators on matured training labels and freeze inspectable predictors."""

from importlib import import_module

import numpy as np
import pandas as pd

from src.strategy.composition.model_artifacts import ModelArtifacts

from .config import digest, invalid
from .factors import causal_output, evaluate_expression
from .research import label_panel


def _features(expressions, panel):
    return pd.concat(
        [evaluate_expression(expr, panel).stack().rename(index) for index, expr in enumerate(expressions)],
        axis=1,
    ).dropna()


def fit_local(profile, expressions, panel, study):
    cfg = study["config"]
    days = cfg["splits"]["train"]
    horizon = cfg["policy"]["horizon"]
    features = _features(expressions, panel)
    target = label_panel(panel["open"], horizon, days).stack().rename("target")
    samples = features.join(target, how="inner").dropna()
    if len(samples) < cfg["mining"]["model_min_samples"]:
        raise invalid("已到期模型训练样本不足")
    values = samples.drop(columns="target").to_numpy()
    center = values.mean(axis=0)
    scale = values.std(axis=0)
    scale[scale == 0] = 1
    standardized = (values - center) / scale
    params = dict(profile["parameters"])
    name = profile["id"]
    if name in {"lightgbm", "xgboost"}:
        params["random_state"] = cfg["policy"]["seed"]
        model = import_module(f"src.strategy.models.{name}_backend").build_model(params)
        fitted = model.fit(standardized, samples["target"].to_numpy())
    elif name == "ridge":
        design = standardized
        fitted = None
        targets = samples["target"].to_numpy()
        intercept = float(targets.mean())
        ridge_weights = np.linalg.solve(
            design.T @ design + float(params.get("alpha", 1.0)) * np.eye(design.shape[1]),
            design.T @ (targets - intercept),
        )
    elif name == "mlp":
        model = import_module("sklearn.neural_network").MLPRegressor(**params, random_state=cfg["policy"]["seed"])
        fitted = model.fit(standardized, samples["target"].to_numpy())
    else:
        estimator = getattr(
            import_module("sklearn.linear_model"),
            {"lasso": "Lasso", "elastic_net": "ElasticNet"}[name],
        )
        model = estimator(**params)
        fitted = model.fit(standardized, samples["target"].to_numpy())
    state = {
        "method": name,
        "expressions": expressions,
        "center": center.tolist(),
        "scale": scale.tolist(),
        "train_end": days[-1],
        "sample_count": len(samples),
    }
    if name in {"lightgbm", "xgboost"}:
        key = digest([study["digest"], name, params, expressions])
        artifact = ModelArtifacts().save(key, fitted, name, params, {"train_end": days[-1], "rows": len(samples)})
        state.update(artifact=artifact["id"], checksum=artifact["sha256"])
    elif name == "ridge":
        state.update(weights=[ridge_weights.tolist()], biases=[intercept])
    elif name == "mlp":
        state.update(
            weights=[row.tolist() for row in fitted.coefs_],
            biases=[row.tolist() for row in fitted.intercepts_],
            activation=fitted.activation,
        )
    else:
        state.update(weights=[fitted.coef_.tolist()], biases=[float(fitted.intercept_)])
    return state


def model_scores(state, panel):
    features = _features(state["expressions"], panel)
    if features.empty:
        return pd.DataFrame(np.nan, index=panel["close"].index, columns=panel["close"].columns)
    values = (features.to_numpy() - np.asarray(state["center"])) / np.asarray(state["scale"])
    if state.get("artifact"):
        store = ModelArtifacts()
        artifact = store.metadata(state["artifact"])
        if not artifact or artifact["sha256"] != state["checksum"] or artifact["backend"] != state["method"]:
            raise invalid("冻结模型产物摘要不一致")
        scores = store.load(artifact).predict(values)
    else:
        for index, (weights, bias) in enumerate(zip(state["weights"], state["biases"], strict=True)):
            values = values @ np.asarray(weights) + np.asarray(bias)
            if index < len(state["weights"]) - 1:
                values = np.maximum(values, 0)
        scores = values.reshape(-1)
    return pd.Series(np.asarray(scores).reshape(-1), index=features.index).unstack().reindex_like(panel["close"])


def model_checks(state, panel):
    return causal_output(lambda data: model_scores(state, data), panel, digest(state))
