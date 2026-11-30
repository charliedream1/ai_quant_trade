"""Exercise durable experiment dependencies and real price replay."""

import json
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest

from src.core.config import get_settings
from src.core.exceptions import BusinessError
from src.strategy import StrategyStore
from src.strategy.composition.validation import digest
from src.strategy.workbench import adapters
from src.strategy.workbench.service import Workbench


def _wait(experiment, kind):
    until = monotonic() + 15
    while monotonic() < until:
        step = Workbench().detail(experiment)["steps"][kind]
        if step and step["status"] not in {"queued", "running"}:
            return step
        sleep(0.05)
    pytest.fail(f"Step {kind} did not finish.")


def _config(**extra):
    return {
        "engine": "event",
        "market": "CN",
        "source": "snapshot",
        "initial_capital": 1000000,
        "symbols": ["600519"],
        "start_date": "2025-04-07",
        "end_date": "2025-04-09",
        **extra,
    }


def test_execution_change_reuses_snapshot_and_preserves_original_run(client):
    data = {
        "market": "CN",
        "is_mock": False,
        "source": "isolated integration fixture",
        "history": {
            "600519": [
                {"date": day, "open": value, "high": value, "low": value, "close": value, "volume": 100000}
                for day, value in zip(("2025-04-07", "2025-04-08", "2025-04-09"), (100, 101, 102), strict=True)
            ]
        },
    }
    snapshot = digest(data)
    root = get_settings().data_dir / "pipeline_snapshots"
    root.mkdir(exist_ok=True)
    (root / (snapshot[:24] + ".json")).write_text(json.dumps(data), encoding="utf-8")
    strategy = StrategyStore().import_example("egs/examples/strategy_examples/standard_port_strategy.py")
    config = _config(strategy_id=strategy["id"], snapshot_id=snapshot)
    workbench = Workbench()
    experiment = workbench.save("Versioned replay", config)["id"]
    with pytest.raises(BusinessError):
        workbench.start(experiment, 1, "backtest")
    source = workbench.start(experiment, 1, "data")
    assert _wait(experiment, "data")["status"] == "finished"
    workbench.start(experiment, 1, "backtest")
    original = _wait(experiment, "backtest")
    assert original["status"] == "finished", original
    updated = workbench.save("Versioned replay", {**config, "slippage_bps": 10}, experiment, 1)
    assert updated["revision"] == 2
    with pytest.raises(BusinessError):
        workbench.start(experiment, 1, "backtest")
    after = Workbench().detail(experiment)
    assert after["steps"]["data"]["id"] == source["id"]
    assert after["steps"]["backtest"] is None
    workbench.start(experiment, 2, "backtest")
    later = _wait(experiment, "backtest")
    assert later["status"] == "finished", later
    result = Workbench().compare(experiment, [original["id"], later["id"]])
    assert result["dates"] == ["2025-04-07", "2025-04-08", "2025-04-09"]
    assert result["configuration_changes"] == [[f"v2 · #{later['id']}", "slippage_bps", None, 10]]
    comparison, _ = workbench.save_comparison(experiment, [original["id"], later["id"]], "")
    assert Workbench().open_comparison(experiment, comparison)["dates"] == result["dates"]


def test_active_preparation_is_deduplicated_and_keeps_its_revision(client, monkeypatch):
    from threading import Event

    unlocked = Event()

    def prepare(*_):
        if not unlocked.wait(5):
            raise TimeoutError
        return {"coverage": {}}

    monkeypatch.setattr(adapters, "prepare", prepare)
    strategy = StrategyStore().import_example("egs/examples/strategy_examples/standard_port_strategy.py")
    config = _config(strategy_id=strategy["id"], source="market")
    service = Workbench()
    experiment = service.save("Concurrent revisions", config)["id"]
    try:
        with ThreadPoolExecutor(2) as pool:
            rows = list(pool.map(lambda _: Workbench().start(experiment, 1, "data"), range(2)))
        assert rows[0]["id"] == rows[1]["id"]
        service.save("Concurrent revisions", {**config, "symbols": ["600036"]}, experiment, 1)
    finally:
        unlocked.set()
    until = monotonic() + 15
    while monotonic() < until:
        detail = Workbench().detail(experiment)
        if detail["history"][0]["status"] == "finished":
            break
        sleep(0.05)
    assert detail["history"][0]["status"] == "finished"
    assert detail["history"][0]["revision"] == 1
    assert detail["steps"]["data"] is None
