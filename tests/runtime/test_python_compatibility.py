"""Behavioral import and API/CLI coverage shared by the interpreter matrix."""

import importlib
import json
import os
import sys
from datetime import datetime, timezone
from time import perf_counter

import numpy as np
import pytest
from packaging.requirements import Requirement

from src.core.runtime_environment import _requirements
from src.core.timeutil import utc_now, utc_now_iso
from src.strategy.composition.config import template
from src.strategy.composition.validation import compile_plan


@pytest.mark.parametrize(
    "module",
    [
        "src.api.app",
        "src.scheduler.runtime",
        "src.notifications.store",
        "src.engine.live.runner",
        "src.data.eastmoney",
        "src.agent_strategies.graph",
        "src.integration.mcp_client",
    ],
)
def test_runtime_imports_on_the_selected_interpreter(module):
    assert importlib.import_module(module)
    assert (3, 10) <= sys.version_info[:2] < (3, 15)


def test_utc_values_keep_the_storage_contract():
    assert utc_now().tzinfo == timezone.utc
    assert datetime.fromisoformat(utc_now_iso().replace("Z", "+00:00")).utcoffset().total_seconds() == 0


def test_dependency_markers_match_the_active_interpreter():
    lines = _requirements({"project_dependencies": True, "requirements": ["requirements-models.txt"]})
    selected = [
        Requirement(line) for line in lines if not Requirement(line).marker or Requirement(line).marker.evaluate()
    ]
    from importlib.metadata import version

    for req in selected:
        assert req.specifier.contains(version(req.name)), (req.name, version(req.name))
    assert compile_plan(template("etf_risk_allocation"))["portfolio"]["component"] == "hrp"


def test_numeric_optimizers_and_cpu_models_execute():
    import lightgbm
    import torch
    import xgboost
    from scipy.optimize import minimize
    from sklearn.linear_model import Ridge

    x = np.arange(24, dtype=float).reshape(12, 2)
    y = x[:, 0] * 0.5
    result = minimize(lambda values: float((values[0] - 2) ** 2), [0.0])
    assert result.success and abs(result.x[0] - 2) < 1e-5
    assert Ridge().fit(x, y).predict(x).shape == (12,)
    assert lightgbm.LGBMRegressor(n_estimators=2, min_child_samples=2, verbosity=-1, n_jobs=1).fit(x, y).predict(
        x
    ).shape == (12,)
    assert xgboost.XGBRegressor(n_estimators=2, n_jobs=1).fit(x, y).predict(x).shape == (12,)
    tensor = torch.tensor(x, dtype=torch.float32)
    assert torch.nn.Linear(2, 1)(tensor).shape == (12, 1)


def test_optional_sdk_cold_import_is_measured_separately(tmp_path):
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    started = perf_counter()
    module = importlib.import_module("litellm")
    elapsed = perf_counter() - started
    assert callable(module.completion)
    (tmp_path / "sdk-import-time.json").write_text(
        json.dumps({"python": sys.version.split()[0], "litellm_import_seconds": elapsed}, indent=2), encoding="utf-8"
    )


def test_api_cli_and_tracing_status(client, cli_command):
    health = client.get("/api/v1/health").json()
    assert health["code"] == 0 and health["data"]["database"]["writable"]
    status = client.get("/api/v1/system/observability").json()["data"]
    assert status["enabled"] is False and status["active"] is False
    assert not any("key" in name or "url" in name for name in status)
    assert cli_command("pipeline", "templates")["code"] == 0
