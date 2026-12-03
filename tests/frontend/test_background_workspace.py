"""Submitted work survives navigation in the real workspace shell."""

from threading import Event

from playwright.sync_api import expect, sync_playwright

from src.agent import workspace
from src.core.repository import Repository
from src.core.stream_control import stream_cancelled
from src.engine.backtest.runner import BacktestRunner
from src.strategy import StrategyStore


def test_workbench_turn_continues_while_workspace_is_hidden(cli_command, monkeypatch):
    started, release = Event(), Event()

    def provider(*args):
        started.set()
        yield {"type": "message", "data": {"text": "Working on the answer."}}
        assert release.wait(45)
        assert not stream_cancelled()
        yield {"type": "backend_result", "data": {"status": "completed", "text": "Background answer is ready."}}

    monkeypatch.setattr(workspace, "backend_events", provider)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1450, "height": 1000})
            page.goto(cli_command.base_url + "/app/?module=ai&view=main", wait_until="commit", timeout=90000)
            frame = page.frame_locator("iframe.workspace-frame.active")
            frame.locator("#ai-console-input textarea").fill("Continue while I look at another page", timeout=90000)
            frame.locator("#ai-console-backend input").click()
            frame.get_by_role("option", name="模型 API", exact=True).click()
            frame.locator("#ai-console-send").click()
            expect(frame.locator("#ai-console-status")).to_contain_text("后台运行中", timeout=15000)
            assert started.wait(5)
            page.locator('[data-workspace-module="automation"]').click()
            expect(frame.get_by_role("button", name="刷新任务")).to_be_visible(timeout=25000)
            assert Repository().db.scalar("SELECT COUNT(*) FROM ai_workspace_messages WHERE role='assistant'") == 0
            page.locator('[data-workspace-module="ai"]').click()
            expect(frame.locator("#ai-console-status")).to_contain_text("后台运行中")
            release.set()
            expect(frame.get_by_text("Background answer is ready.", exact=True)).to_be_visible(timeout=10000)
            expect(frame.locator("#ai-console-status")).to_contain_text("已完成")
        finally:
            release.set()
            browser.close()


def test_backtest_finishes_while_viewing_other_module(cli_command, monkeypatch):
    strategy = StrategyStore().import_example(
        "egs/examples/strategy_examples/standard_port_strategy.py",
        {"name": "Background backtest", "default_params": {"min_change_pct": 0, "quantity": 200}},
    )
    started, release, finished = Event(), Event(), Event()
    original = BacktestRunner.execute

    def delayed(runner, *args, **kwargs):
        started.set()
        assert release.wait(45)
        outcome = original(runner, *args, **kwargs)
        finished.set()
        return outcome

    monkeypatch.setattr(BacktestRunner, "execute", delayed)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1450, "height": 1100})
            page.goto(
                cli_command.base_url + "/app/?module=simulation&view=backtest", wait_until="commit", timeout=90000
            )
            frame = page.frame_locator("iframe.workspace-frame.active")
            frame.locator("#route-backtest-strategy-id input").wait_for(timeout=90000)
            page.locator('[data-workspace-module="automation"]').click()
            expect(frame.get_by_role("button", name="刷新任务")).to_be_visible(timeout=25000)
            page.locator('[data-workspace-module="simulation"]').click()
            frame.locator("#route-backtest-strategy-id input").fill(str(strategy["id"]), timeout=90000)
            frame.get_by_label("开始日期", exact=True).fill("2026-01-05")
            frame.get_by_label("结束日期", exact=True).fill("2026-01-16")
            frame.get_by_role("button", name="开始回测").click()
            expect(frame.locator("#route-backtest-task-id input")).to_have_value("1", timeout=20000)
            assert started.wait(5)
            page.locator('[data-workspace-module="automation"]').click()
            expect(frame.get_by_role("button", name="刷新任务")).to_be_visible(timeout=25000)
            release.set()
            assert finished.wait(20)
            page.locator('[data-workspace-module="simulation"]').click()
            expect(frame.locator("#backtest-run-status")).to_contain_text("已完成", timeout=25000)
            simulation = next(active for active in page.frames if "/app/simulation/" in active.url)
            simulation.wait_for_function(
                """() => document.querySelector("#backtest-run-equity .js-plotly-plot")
                    ?.data?.some(trace => trace.x?.length > 1)""",
                timeout=25000,
            )
            assert BacktestRunner().performance(1)
            page.goto("about:blank", wait_until="commit")
        finally:
            release.set()
            browser.close()
