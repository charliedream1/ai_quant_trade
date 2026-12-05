"""Persist a monitoring job and reconcile its orders against the paper ledger."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Barrier

import pytest
from playwright.sync_api import expect, sync_playwright

from src.core.repository import Repository
from src.engine.market.resource_pool import ResourcePoolService
from src.engine.paper import decisions
from src.engine.paper.account import PaperAccountService
from src.engine.paper.monitoring import PaperMonitoring, market_session
from src.scheduler.calendar_setup import initialize_calendar
from src.scheduler.executor import SchedulerService
from src.strategy.strategy_store import StrategyStore


def test_portfolio_monitor_uses_frozen_version_and_records_one_execution(client, monkeypatch):
    from src.strategy.composition.accounts import PipelineAccounts
    from src.strategy.composition.config import template
    from src.strategy.composition.service import PipelineService
    from src.strategy.composition.store import PipelineStore

    store = PipelineStore()
    version = store.publish(store.save_draft(template("rule_trend"))["id"])
    account = PipelineAccounts(store).create(version["id"], "Portfolio monitor fixture")
    pool = ResourcePoolService().create_pool("Portfolio monitoring pool")
    ResourcePoolService().add_symbols(pool["id"], "600519")
    monitoring = PaperMonitoring()
    saved = monitoring.save("portfolio", account["id"], {"pool_id": pool["id"], "automated": True})
    assert saved["version_id"] == version["id"]
    initialize_calendar()
    requests = []

    def start(_, request):
        requests.append(request)
        return {"id": "recorded-run"}

    monkeypatch.setattr(PipelineService, "start", start)
    monkeypatch.setattr(PipelineService, "detail", lambda *_: {"id": "recorded-run", "status": "finished"})
    opening = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    closing = datetime(2026, 12, 4, 7, 0, tzinfo=timezone.utc)
    assert decisions.run_monitor("portfolio", account["id"], now=opening)["skipped"]
    for _ in range(3):
        assert decisions.run_monitor("portfolio", account["id"], now=closing)["portfolio_run_id"] == "recorded-run"
    assert len(requests) == 1 and requests[0]["symbols"] == ["600519"]
    assert requests[0]["account_id"] == account["id"]


def _account_and_pool():
    paper = PaperAccountService()
    account = paper.create({"name": "Paper monitoring fixture", "initial_capital": 500000, "market": "CN"})
    pool = ResourcePoolService().create_pool("Paper monitoring fixture pool")
    ResourcePoolService().add_symbols(pool["id"], "600519")
    return paper, account, pool


def test_scheduled_strategy_records_one_fill_and_persists_configuration(client, monkeypatch):
    paper, account, pool = _account_and_pool()
    identifier = account["id"]
    source = Path("egs/examples/strategy_examples/dual_ma_strategy.py").read_text(encoding="utf-8")
    strategy = StrategyStore().create({"name": "Paper fixture strategy", "code": source, "status": "可用"})
    settings = PaperMonitoring()
    values = {
        "pool_id": pool["id"],
        "strategy_id": strategy["id"],
        "interval": 15,
        "enabled": True,
        "automated": True,
        "parameters": {"fast_window": 2, "slow_window": 5},
    }
    saved = settings.save("paper", identifier, values)
    assert settings.save("paper", identifier, values)["job_id"] == saved["job_id"]
    assert PaperMonitoring().settings("paper", identifier)["parameters"]["slow_window"] == 5
    initial = account["initial_cash"]
    initialize_calendar()
    now = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    assert market_session("CN", now)[1]
    assert not market_session("CN", datetime(2026, 12, 5, 2, 0, tzinfo=timezone.utc))[1]
    monkeypatch.setattr(decisions, "market_session", lambda market, _: market_session(market, now))
    history = [
        {"date": f"2026-11-{day:02}", "open": close, "high": close, "low": close, "close": close, "volume": 10000}
        for day, close in enumerate((9, 8, 7, 6, 5, 20), 10)
    ]
    monkeypatch.setattr(decisions, "load_history", lambda *args: {"kline": history})
    first = SchedulerService().trigger(saved["job_id"])
    assert first["status"] == "成功", first
    fills = paper.fills(identifier)["items"]
    assert len(fills) == 1 and fills[0]["quantity"] == 100
    SchedulerService().trigger(saved["job_id"])
    assert paper.fills(identifier)["total"] == 1
    assert paper.positions(identifier)[0]["quantity"] == 100
    assert paper.get(identifier)["current_cash"] == pytest.approx(initial - fills[0]["price"] * 100 - fills[0]["fee"])
    nav = Repository().db.query_one("SELECT * FROM paper_nav_history WHERE account_id=?", (identifier,))
    assert nav["total_asset"] == pytest.approx(nav["cash"] + nav["market_value"])
    paused = settings.save("paper", identifier, {"enabled": False})
    assert paused["job_id"] == saved["job_id"] and paused["next_run_at"] is None


def test_two_accounts_run_different_strategies_and_universes_independently(client, monkeypatch):
    paper, first, first_pool = _account_and_pool()
    second = paper.create({"name": "Second strategy account", "initial_capital": 800000, "market": "CN"})
    pools = ResourcePoolService()
    second_pool = pools.create_pool("Second strategy universe")
    pools.add_symbols(second_pool["id"], "000001")
    strategy_store = StrategyStore()
    examples = Path("egs/examples/strategy_examples")
    first_strategy, second_strategy = [
        strategy_store.create(
            {"name": entry, "code": (examples / f"{entry}.py").read_text(encoding="utf-8"), "status": "可用"}
        )
        for entry in ("dual_ma_strategy", "function_signal_strategy")
    ]
    monitoring = PaperMonitoring()
    first_settings = monitoring.save(
        "paper",
        first["id"],
        {
            "pool_id": first_pool["id"],
            "strategy_id": first_strategy["id"],
            "interval": 15,
            "enabled": True,
            "automated": True,
            "parameters": {"fast_window": 2, "slow_window": 5},
        },
    )
    second_settings = monitoring.save(
        "paper",
        second["id"],
        {
            "pool_id": second_pool["id"],
            "strategy_id": second_strategy["id"],
            "interval": 30,
            "enabled": True,
            "automated": True,
            "parameters": {"close_threshold": 10.0, "quantity": 200},
        },
    )
    assert first_settings["job_id"] != second_settings["job_id"]
    initialize_calendar()
    now = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(decisions, "market_session", lambda market, _: market_session(market, now))
    barrier = Barrier(2, timeout=15)

    def load_controlled_history(_data, symbol, *_args):
        prices = {"600519": (9, 8, 7, 6, 5, 20), "000001": (11, 12, 13)}
        barrier.wait()
        return {
            "kline": [
                {"date": f"2026-11-{day:02}", "open": close, "high": close, "low": close, "close": close}
                for day, close in enumerate(prices[symbol], 10)
            ]
        }

    monkeypatch.setattr(decisions, "load_history", load_controlled_history)
    job_ids = [first_settings["job_id"], second_settings["job_id"]]
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda job_id: SchedulerService().trigger(job_id), job_ids))
    assert [outcome["status"] for outcome in outcomes] == ["成功", "成功"]

    for account, symbol, quantity in ((first, "600519", 100), (second, "000001", 200)):
        identifier = account["id"]
        assert [(row["symbol"], row["quantity"]) for row in paper.positions(identifier)] == [(symbol, quantity)]
        fills = paper.fills(identifier)["items"]
        assert len(fills) == 1 and fills[0]["symbol"] == symbol
        assert paper.get(identifier)["current_cash"] == pytest.approx(
            account["initial_cash"] - fills[0]["price"] * quantity - fills[0]["fee"]
        )
    paused = monitoring.save("paper", first["id"], {"enabled": False})
    assert paused["job_id"] == job_ids[0]
    assert monitoring.settings("paper", second["id"])["enabled"]
    SchedulerService().trigger(job_ids[1])
    assert paper.fills(first["id"])["total"] == paper.fills(second["id"])["total"] == 1


def test_paper_account_page_saves_pool_and_returns_to_same_account(cli_command):
    paper, account, pool = _account_and_pool()
    second = paper.create({"name": "Second browser paper account", "market": "CN"})
    settings = PaperMonitoring()
    with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
        page = browser.new_page(viewport={"width": 1440, "height": 1050})
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang', 'zh')")
        page.goto(cli_command.base_url + "/app/", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        account_picker = frame.locator("#home-paper-account input")
        entry = frame.locator("#home-paper-manage a")
        expect(entry).to_have_attribute(
            "href", f"/app/?module=simulation&view=paper&paper_selection=paper%3A{second['id']}", timeout=90000
        )
        account_picker.click()
        frame.get_by_role("option", name=f"Paper monitoring fixture · CN · #{account['id']}").click()
        expect(entry).to_have_attribute(
            "href", f"/app/?module=simulation&view=paper&paper_selection=paper%3A{account['id']}", timeout=90000
        )
        entry.click()
        selector = frame.locator("#paper-account-selector input")
        expect(selector).to_have_value("Paper monitoring fixture · CN · #" + str(account["id"]), timeout=90000)
        expect(frame.locator("#paper-monitor-status")).to_contain_text("下次监控")
        frame.locator("#paper-monitor-pool input").click()
        frame.get_by_role("option", name="Paper monitoring fixture pool · 1").click()
        frame.locator("#paper-monitor-save").click()
        expect(frame.locator("#paper-monitor-status")).to_contain_text("下次监控")
        page.wait_for_function(
            """() => document.querySelector('iframe.workspace-frame.active')?.contentDocument
                ?.querySelector('#paper-monitor-pool input')?.value.includes('fixture pool')"""
        )
        assert settings.settings("paper", account["id"])["pool_id"] == pool["id"]
        page.goto(cli_command.base_url + "/app/", wait_until="domcontentloaded")
        expect(frame.locator("#home-data-status")).to_contain_text("Paper monitoring fixture", timeout=90000)
        before = frame.locator("#home-kpis").inner_text()
        fill = paper.order(account["id"], {"symbol": "600519", "side": "buy", "order_type": "market", "quantity": 100})
        assert fill["filled_qty"] == 100
        expect(frame.locator("#home-kpis")).not_to_have_text(before, timeout=25000)
        expect(entry).to_have_attribute(
            "href", f"/app/?module=simulation&view=paper&paper_selection=paper%3A{account['id']}"
        )
