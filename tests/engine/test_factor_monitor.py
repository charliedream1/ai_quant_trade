"""Factor monitoring diagnostics regression tests."""

from __future__ import annotations

from datetime import date, timedelta

from src.core.timeutil import today_date


def test_factor_monitor_includes_diagnostic_outputs(client):
    from src.engine.research.factor_monitor import FactorMonitorService

    payload = FactorMonitorService().monitor("600519,300750,000001,688981,300124", persist=False)

    assert payload["metrics"]
    assert payload["ic_decay"]
    assert payload["quantile_history"]
    assert payload["style_exposure"]
    assert {1, 3, 5, 10} <= {int(row["horizon_days"]) for row in payload["ic_decay"]}
    assert {
        "rank_ic_mean",
        "rank_ic_std",
        "avg_turnover_rate",
        "capacity_hint",
    } <= set(payload["metrics"][0])
    assert {"date", "quantile", "forward_return"} <= set(payload["quantile_history"][0])
    assert {"style_factor", "exposure", "hint"} <= set(payload["style_exposure"][0])
    assert all(row["sample_size"] >= 2 for row in payload["quantile_history"])


def test_expired_membership_preserves_history_without_a_stale_snapshot(client):
    from src.engine.research.factor_monitor import FactorMonitorService
    from src.engine.research.monitor_universe import MonitorUniverses

    service = FactorMonitorService()
    cutoff = date.fromisoformat(today_date())
    membership_end = (cutoff - timedelta(days=20)).isoformat()
    version = MonitorUniverses(service.repo, service.data, service._config()).save_memberships(
        {
            "source": "Regression fixture",
            "memberships": [
                {"symbol": symbol, "valid_from": "2024-01-01", "valid_to": membership_end}
                for symbol in service._config()["default_universe"]
            ],
        }
    )["version"]

    report = service.monitor(as_of=cutoff.isoformat(), membership_version=version, persist=False)

    assert report["ic_history"]
    assert all(row["date"] <= membership_end for row in report["ic_history"])
    assert report["snapshots"] == []
    assert all(not metric["snapshot_date"] for metric in report["metrics"])
