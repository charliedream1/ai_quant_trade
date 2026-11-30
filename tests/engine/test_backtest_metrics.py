"""Backtest performance metric contracts."""

import pytest

from src.engine.backtest import comparison
from src.engine.backtest.engines import _metrics
from src.engine.backtest.saved_runs import SavedRun


def test_metrics_include_risk_trade_and_execution_breakdown() -> None:
    trades = [
        {
            "pnl": 120.0,
            "commission": 2.0,
            "open_value": 1000.0,
            "close_value": 1120.0,
            "holding_days": 4,
        },
        {
            "pnl": -60.0,
            "commission": 1.5,
            "open_value": 800.0,
            "close_value": 740.0,
            "holding_days": 2,
        },
    ]
    curve = {
        "dates": ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
        "exposure": [0.0, 0.5, 0.8, 0.0],
    }
    metrics = _metrics(
        initial_cash=10000.0,
        equity=[10000.0, 10100.0, 9950.0, 10060.0],
        benchmark=[10000.0, 10030.0, 10020.0, 10040.0],
        drawdown=[0.0, 0.0, -0.0149, 0.0],
        trades=trades,
        data_source="mock-local",
        payload={"order_type": "market", "price_adjustment": "qfq"},
        curve=curve,
    )

    assert metrics["trade_count"] == 2
    assert metrics["win_count"] == 1
    assert metrics["loss_count"] == 1
    assert metrics["annual_volatility"] > 0
    assert metrics["profit_factor"] == 2.0
    assert metrics["commission_paid"] == 3.5
    assert metrics["turnover_ratio"] == 0.366
    assert metrics["average_exposure"] == 0.325
    assert metrics["max_drawdown_duration_days"] == 0
    assert metrics["data_source"] == "mock-local"


def test_saved_results_use_identical_dates_and_preserve_full_run_turnover(monkeypatch):
    days = ["2025-03-03", "2025-03-04", "2025-03-05", "2025-03-06"]
    earlier = SavedRun(
        "First",
        "CN",
        "1",
        "simple",
        {},
        {"turnover_ratio": 0.5},
        {"dates": days, "equity": [80, 100, 120, 110]},
    )
    later = SavedRun(
        "Second",
        "CN",
        "2",
        "composition",
        {},
        {},
        {"dates": days[1:], "equity": [50, 55, 52], "benchmark": [80, 80, 88]},
        "Saved benchmark",
    )
    runs = {"backtest:1": earlier, "workshop:2": later}
    monkeypatch.setattr(comparison, "load_saved_run", runs.__getitem__)
    result = comparison.compare_saved_runs(list(runs), "CN")
    assert result["dates"] == days[1:]
    first, second = result["runs"]
    assert first["equity"] == [1, 1.2, 1.1]
    assert first["metrics"]["return"] == pytest.approx(0.1)
    assert first["metrics"]["drawdown"] == pytest.approx(110 / 120 - 1)
    assert first["full_run"]["turnover"] == 0.5
    assert "benchmark_return" not in first["metrics"]
    assert second["metrics"]["excess_return"] == pytest.approx(0.04 - 0.1)
    monkeypatch.setattr(comparison, "index_closes", lambda market, symbol, dates: {dates[0]: 4000})
    result = comparison.compare_saved_runs(list(runs), "CN", "sh000300")
    assert result["benchmark"] == []
    assert "缺少 2" in result["warning"]
    assert result["runs"][1]["saved_benchmark"] == []
