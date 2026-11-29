"""Backtest pool dates, provenance and canonical symbol regression tests."""

import pytest

from src.engine.backtest import BacktestRunner
from src.engine.backtest.pool_ranking import rank_pool
from src.engine.backtest.pools import (
    WORKFLOW_POOL_SOURCE,
    freeze_pool,
    load_candidates,
    normalize_pool_symbols,
    verified_pool,
)
from src.strategy import StrategyStore


def test_pool_ranking_excludes_cutoff_and_future_rows():
    history = {
        "000001": [
            {"date": "2025-03-27", "close": 10},
            {"date": "2025-03-28", "close": 11},
            {"date": "2025-03-31", "close": 12},
            {"date": "2025-04-01", "close": 1},
        ],
        "600519": [
            {"date": "2025-03-27", "close": 20},
            {"date": "2025-03-28", "close": 21},
            {"date": "2025-03-31", "close": 22},
            {"date": "2025-04-01", "close": 1000},
        ],
    }
    assert [symbol for symbol, _ in rank_pool(history, "2025-04-01", "momentum", 2)] == ["000001", "600519"]


def test_pool_snapshot_rejects_changed_date_market_and_membership():
    candidate = {"market": "CN", "source": "resource:1", "rows": [("000001", "Ping An Bank")], "evidence": {}}
    snapshot = freeze_pool(candidate, ["000001"], "2025-04-01", {"rule": "momentum"})
    assert verified_pool(snapshot, "CN", "2025-04-01")["symbols"] == ["000001"]
    with pytest.raises(ValueError, match="起始日期"):
        verified_pool(snapshot, "CN", "2025-04-02")
    with pytest.raises(ValueError, match="市场"):
        verified_pool(snapshot, "US", "2025-04-01")
    with pytest.raises(ValueError, match="校验失败"):
        verified_pool({**snapshot, "symbols": ["600519"]}, "CN", "2025-04-01")
    assert normalize_pool_symbols(["000001", "SZ000001"], "CN") == ["000001"]


@pytest.mark.parametrize("source", ["manual", WORKFLOW_POOL_SOURCE])
def test_backtest_results_record_the_exact_applied_subset(client, source):
    strategy = StrategyStore().import_example("egs/examples/strategy_examples/standard_port_strategy.py")
    candidate = {
        "market": "CN",
        "source": source,
        "rows": [("600519", "Kweichow Moutai"), ("000001", "Ping An Bank")],
        "evidence": {},
    }
    if source == WORKFLOW_POOL_SOURCE:
        candidate = load_candidates("CN", source)
        assert [symbol for symbol, _ in candidate["rows"]] == ["000001", "300750", "600519"]
        assert candidate["evidence"]["purpose"] == "workflow_validation"
    frozen = freeze_pool(candidate, ["600519"], None)
    runner = BacktestRunner()
    result = runner.create(
        {
            "strategy_id": strategy["id"],
            "start_date": "2026-01-05",
            "end_date": "2026-01-16",
            "symbols": ["000001"],
            "pool_snapshot": frozen,
        }
    )
    assert result["status"] == "finished"
    assert result["symbols"] == ["600519"]
    assert result["parameter_snapshot"]["run"]["pool_snapshot"] == frozen
