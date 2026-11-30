"""Conservation, causal timing and institutional-signal invariants."""

import json
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from types import SimpleNamespace

import pytest

from src.engine.composition.benchmark import BenchmarkLedger
from src.engine.composition.book import PortfolioBook
from src.engine.composition.corporate_actions import apply_actions, cash_interest, settle_close_payments
from src.engine.composition.simulation import CompositionSimulation
from src.portfolio.allocation import allocate
from src.strategy.components.institutional import evaluate
from src.strategy.composition.config import config
from src.strategy.composition.contracts import Frame
from src.strategy.composition.validation import compile_plan


def test_legacy_rotation_is_synchronized_and_delayed():
    spec = spec_from_file_location("industry_extension_test", "egs/examples/strategy_examples/industry_rotation_strategy.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    results = []
    for order in [("A", "B"), ("B", "A")]:
        strategy = module.IndustryRotationStrategy({"lookback": 5, "top_n": 1})
        strategy.on_start({})
        for i in range(1, 7):
            for symbol in order:
                strategy.on_bar(
                    {
                        "symbol": symbol,
                        "date": f"2024-01-{i:02d}",
                        "close": 100 if i < 6 else 110 if symbol == "A" else 120,
                    }
                )
        rows = []
        for symbol in order:
            rows.extend(
                strategy.on_bar({"symbol": symbol, "date": "2024-01-07", "close": 1000 if symbol == "A" else 1})
            )
        results.append({r["symbol"]: r["side"] for r in rows})
        assert strategy.on_bar({"symbol": order[-1], "date": "2024-01-07", "close": 50}) == []
    assert results == [{"A": "sell", "B": "buy"}] * 2


@pytest.mark.parametrize("kind", ["split", "cash_dividend"])
def test_corporate_actions_conserve_value_and_do_not_repeat(kind):
    book = PortfolioBook(1000, {"main": 1.0})
    book.prices["A"] = 100
    book.advance("2024-01-02")
    book.sleeves["main"].fill("A", 10, 100, 0, 0, 0, "2024-01-02", "market")
    tree = SimpleNamespace(risk=SimpleNamespace(state={"price_peaks": {"A": 100}}), children=[])
    event = {"id": "one", "type": kind, "source": "fixture", "available_at": "2024-01-03T08:00:00+08:00"}
    event.update(ratio=2) if kind == "split" else event.update(net_cash_per_share=10)
    opens = {
        "A": {
            "open": 50 if kind == "split" else 90,
            "close": 50 if kind == "split" else 90,
            "corporate_actions": [event],
        }
    }
    before = book.nav()
    rows = apply_actions(book, opens, "2024-01-03", tree)
    assert book.nav() == before and rows
    assert apply_actions(book, opens, "2024-01-03", tree) == []
    assert book.nav() == before
    restored = PortfolioBook(1000, {"main": 1.0}, book.serialize())
    assert apply_actions(restored, opens, "2024-01-03", tree) == []


def test_cash_interest_is_income_without_unit_creation():
    book = PortfolioBook(36500, {"main": 0.5})
    book.prices = {}
    before = deepcopy(book.serialize())
    rows = [
        {"date": "2024-01-01", "annual_rate": 0.02, "available_at": "2024-01-01T08:00:00+08:00", "source": "fixture"}
    ]
    event = cash_interest(book, rows, "2024-01-02", "2024-01-03")
    assert event["amount"] == pytest.approx(2)
    assert book.nav() == pytest.approx(36502)
    assert book.sleeves["main"].state["units"] == before["sleeves"]["main"]["units"]


def test_dividend_receivable_survives_sale_restart_and_year_boundary():
    book = PortfolioBook(1000, {"main": 1.0})
    book.prices["A"] = 100
    book.advance("2024-12-27")
    book.sleeves["main"].fill("A", 10, 100, 0, 0, 0, book.last_day, "market")
    tree = SimpleNamespace(risk=SimpleNamespace(state={"price_peaks": {"A": 100}}), children=[])
    event = {
        "id": "year-end",
        "type": "cash_dividend",
        "net_cash_per_share": 10,
        "pay_date": "2025-01-06",
        "source": "fixture",
        "available_at": "2024-12-30T08:00:00+08:00",
    }
    apply_actions(book, {"A": {"corporate_actions": [event]}}, "2024-12-30", tree)
    assert book.nav() == 1000 and book.cash() == 0 and book.receivables() == 100
    assert settle_close_payments(book, "2024-12-31") == []
    book.sleeves["main"].fill("A", -10, 90, 0, 1, 0, "2024-12-31", "market")
    restored = PortfolioBook(1000, {"main": 1.0}, book.serialize())
    assert restored.nav() == 1000 and restored.cash() == 900 and restored.positions() == {}
    payment = settle_close_payments(restored, "2025-01-06")
    assert payment[0]["amount"] == 100 and restored.cash() == 1000 and restored.receivables() == 0
    assert settle_close_payments(restored, "2025-01-06") == []


def test_dated_same_day_dividend_is_not_spendable_at_open():
    book = PortfolioBook(1000, {"main": 1.0})
    book.prices["A"] = 100
    book.sleeves["main"].fill("A", 10, 100, 0, 0, 0, "2024-01-02", "market")
    tree = SimpleNamespace(risk=SimpleNamespace(state={"price_peaks": {}}), children=[])
    event = {
        "id": "same-day",
        "type": "cash_dividend",
        "net_cash_per_share": 10,
        "pay_date": "2024-01-03",
        "available_at": "2024-01-03T08:00:00+08:00",
        "source": "fixture",
    }
    apply_actions(book, {"A": {"corporate_actions": [event]}}, "2024-01-03", tree)
    assert book.cash() == 0 and book.receivables() == 100
    settle_close_payments(book, "2024-01-03")
    assert book.cash() == 100 and book.receivables() == 0


def test_total_return_benchmark_reinvests_dividends(research_bundle):
    meta = research_bundle["metadata"]["510300"]
    snapshot = {"history": {"510300": []}, "metadata": {"510300": meta}, "cash_rates": []}
    benchmark = BenchmarkLedger(1000, snapshot, "")
    assert benchmark.step("2024-01-02", {"510300": {"open": 100, "close": 100, "corporate_actions": []}}) == 1000
    event = {
        "id": "div",
        "type": "cash_dividend",
        "net_cash_per_share": 10,
        "available_at": "2024-01-03T08:00:00+08:00",
        "source": "fixture",
    }
    assert benchmark.step(
        "2024-01-03", {"510300": {"open": 90, "close": 90, "corporate_actions": [event]}}
    ) == pytest.approx(1000)
    assert benchmark.step(
        "2024-01-04", {"510300": {"open": 100, "close": 100, "corporate_actions": []}}
    ) == pytest.approx(1000 / 0.9)


def test_financial_score_and_optimizer_constraints(research_bundle):
    names = ["600519", "000858", "000001"]
    history = {s: research_bundle["history"][s] for s in names}
    frame = Frame.create(history[names[0]][-1]["date"], history, research_bundle["metadata"])
    scores = evaluate(
        "financial_score",
        names,
        frame,
        {"style": "quality", "min_assets": 3, "min_coverage": 1.0, "minimum_dividend_coverage": 1.0},
    )
    assert scores["600519"].value > scores["000858"].value > scores["000001"].value
    params = {
        **config()["defaults"]["portfolio"],
        "benchmark_id": "user_declared_index",
        "exposure": 1.0,
        "max_weight": 0.5,
        "max_active_weight": 0.1,
        "tracking_error_limit": 0.04,
    }
    weights, info = allocate("index_enhancement", scores, frame, params)
    assert sum(weights.values()) == pytest.approx(1)
    assert info["tracking_error_ex_ante"] <= params["tracking_error_limit"] + 1e-5
    assert abs(info["active_beta"]) <= params["beta_active_limit"] + 1e-5
    assert abs(info["active_size"]) <= params["size_active_limit"] + 1e-5
    assert all(abs(weights[s] - info["benchmark_weights"][s]) <= params["max_active_weight"] + 1e-6 for s in names)


def test_benchmark_same_weight_revision_rebalances_after_restart(research_bundle):
    metadata = {s: deepcopy(research_bundle["metadata"]["510300"]) for s in ["A", "B"]}
    for meta in metadata.values():
        meta["benchmark_weights"] = [
            {
                "benchmark_id": "custom",
                "weight": 0.5,
                "effective_from": day,
                "available_at": day + "T08:00:00+08:00",
                "source": "fixture",
                "beta": 1,
                "size_exposure": 0,
            }
            for day in ["2024-01-02", "2024-01-03"]
        ]
    snapshot = {"metadata": metadata, "history": {"A": [], "B": []}}
    ledger = BenchmarkLedger(200, snapshot, "custom")

    def prices(a):
        return {s: {"open": p, "close": p, "corporate_actions": []} for s, p in [("A", a), ("B", 100)]}

    ledger.step("2024-01-02", prices(100))
    ledger.step("2024-01-03", prices(200))
    restored = BenchmarkLedger(200, snapshot, "custom", json.loads(json.dumps(ledger.state)))
    restored.step("2024-01-04", prices(200))
    assert restored.state["positions"] == {"A": 0.75, "B": 1.5}
    assert restored.state["pending"] is None
    assert restored.step("2024-01-05", prices(400)) == 450


@pytest.mark.parametrize("rejected", [1, 3])
def test_dividend_rejections_do_not_become_missing_data(research_bundle, rejected):
    names = ["600519", "000858", "000001"]
    meta = deepcopy(research_bundle["metadata"])
    for symbol in names[:rejected]:
        meta[symbol]["financials"][0]["values"]["dividend_coverage"] = 0.5
    frame = Frame.create("2024-06-03", {s: research_bundle["history"][s] for s in names}, meta)
    result = evaluate(
        "financial_score",
        names,
        frame,
        {"style": "dividend", "min_assets": 3, "min_coverage": 1.0, "minimum_dividend_coverage": 1.0},
    )
    assert sum(row.status == "reject" for row in result.values()) == rejected
    assert all(row.status != "unknown" for row in result.values())


def test_incomplete_benchmark_and_missing_financials_fail(research_bundle):
    frame = Frame.create(
        "2024-06-03", {s: research_bundle["history"][s] for s in ["600519", "000858"]}, research_bundle["metadata"]
    )
    scores = evaluate(
        "financial_score",
        frame.active(),
        frame,
        {"style": "quality", "min_assets": 2, "min_coverage": 1.0, "minimum_dividend_coverage": 1.0},
    )
    params = {
        **config()["defaults"]["portfolio"],
        "benchmark_id": "user_declared_index",
        "exposure": 1.0,
        "max_weight": 0.7,
    }
    with pytest.raises(ValueError, match="sum to one"):
        allocate("index_enhancement", scores, frame, params)
    empty = Frame.create("2024-06-03", frame.mutable_history(), {})
    with pytest.raises(ValueError, match="coverage"):
        evaluate(
            "financial_score",
            empty.active(),
            empty,
            {"style": "quality", "min_assets": 2, "min_coverage": 1.0, "minimum_dividend_coverage": 1.0},
        )


def _conservation_setup(research_bundle):
    symbol = "510300"
    history = deepcopy(research_bundle["history"][symbol][:24])
    days = [r["date"] for r in history][-3:]
    history = history[:-3]
    for index, day in enumerate(days):
        raw = 100 if index < 2 else 90
        history.append(
            {
                "date": day,
                "open": raw,
                "high": raw,
                "low": raw,
                "close": raw,
                "volume": 1000000,
                "corporate_actions": [],
            }
        )
    history[-1]["corporate_actions"] = [
        {
            "id": "div",
            "type": "cash_dividend",
            "net_cash_per_share": 10,
            "available_at": days[-1] + "T08:00:00+08:00",
            "source": "fixture",
        }
    ]
    definition = {
        "schema_version": 1,
        "name": "Conservation",
        "universe": {"symbols": [symbol]},
        "nodes": [],
        "output": "universe",
        "portfolio": {"component": "equal", "params": {"exposure": 1.0, "max_weight": 1.0}},
        "risk": {
            "max_exposure": 1.0,
            "max_weight": 1.0,
            "max_sector_weight": 1.0,
            "max_cluster_weight": 1.0,
            "target_volatility": 0.0,
            "stop_loss": 0.0,
            "atr_multiple": 0.0,
            "trailing_stop": 0.0,
        },
        "execution": {
            "initial_capital": 1000,
            "lot_size": 1,
            "commission_rate": 0.0,
            "slippage_rate": 0.0,
            "max_participation": 1.0,
            "rebalance_band": 0.0,
        },
        "rebalance_sessions": 1,
    }
    snapshot = {
        "research_contract": 1,
        "market": "CN",
        "source": "fixture",
        "is_mock": True,
        "history": {symbol: history},
        "metadata": {symbol: {**research_bundle["metadata"][symbol], "lot_size": 1, "settlement_sessions": 0}},
        "cash_rates": research_bundle["cash_rates"],
    }
    request = {
        "mode": "backtest",
        "market": "CN",
        "start_date": days[0],
        "end_date": days[-1],
        "agent_mode": "off",
        "execution_costs": {
            "slippage_mode": "none",
            "buy_commission_rate": 0.0,
            "sell_commission_rate": 0.0,
            "minimum_commission": 0.0,
            "sell_tax_rate": 0.0,
            "transfer_rate": 0.0,
            "other_fee_rate": 0.0,
        },
    }
    return compile_plan(definition), snapshot, request


def test_full_ledger_does_not_credit_past_interest_on_new_dividends(research_bundle):
    plan, snapshot, request = _conservation_setup(research_bundle)
    result = CompositionSimulation(plan, snapshot, request, None, lambda *args: None).run()
    assert not result["decision_errors"]
    dividends = [event for event in result["economic_flows"] if event["type"] == "cash_dividend"]
    assert dividends and dividends[0]["cash_income"] == 100
    interest = [event for event in result["economic_flows"] if event["type"] == "cash_interest"]
    assert interest[-1]["amount"] < 0.001
    assert result["curve"]["benchmark"][-1] == pytest.approx(1000)


def test_paper_gap_processes_economic_events_once(research_bundle):
    plan, snapshot, request = _conservation_setup(research_bundle)
    rows = snapshot["history"]["510300"]
    final = deepcopy(rows[-1])
    final["date"] = research_bundle["history"]["510300"][24]["date"]
    final["corporate_actions"] = []
    rows.append(final)
    initial = CompositionSimulation(
        plan, snapshot, {**request, "end_date": rows[-3]["date"]}, None, lambda *args: None
    ).run()
    jump = CompositionSimulation(
        plan,
        snapshot,
        {**request, "mode": "paper", "end_date": rows[-1]["date"]},
        None,
        lambda *args: None,
        initial["ledger"],
    ).run()
    daily = CompositionSimulation(
        plan,
        snapshot,
        {**request, "mode": "paper", "end_date": rows[-2]["date"]},
        None,
        lambda *args: None,
        initial["ledger"],
    ).run()
    daily = CompositionSimulation(
        plan,
        snapshot,
        {**request, "mode": "paper", "end_date": rows[-1]["date"]},
        None,
        lambda *args: None,
        daily["ledger"],
    ).run()
    assert jump["account"]["positions"] == daily["account"]["positions"]
    assert jump["account"]["cash"] == pytest.approx(daily["account"]["cash"])
    assert jump["curve"]["benchmark"] == pytest.approx(daily["curve"]["benchmark"])
    assert len([e for e in jump["economic_flows"] if e["type"] == "cash_dividend"]) == 1
    repeated = CompositionSimulation(
        plan,
        snapshot,
        {**request, "mode": "paper", "end_date": rows[-1]["date"]},
        None,
        lambda *args: None,
        jump["ledger"],
    ).run()
    assert repeated["account"] == jump["account"]
    assert repeated["economic_flows"] == jump["economic_flows"]
