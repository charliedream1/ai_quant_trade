"""Browser regression tests for market rule views and standalone reports."""

from threading import Event
from time import sleep

import pytest
from playwright.sync_api import expect, sync_playwright

from src.api.routes import research_workspace
from src.engine.insights import execution


@pytest.mark.parametrize("navigate_before_cancel", [False, True])
def test_pending_report_stops_without_blocking_rule_view(cli_command, monkeypatch, tmp_path, navigate_before_cancel):
    entered, stopped = Event(), Event()
    monkeypatch.setenv("ALL_IN_ONE_RESEARCH_OUTPUT_ROOT", str(tmp_path / "exports"))
    monkeypatch.setattr(research_workspace, "executable", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "version", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "discover", lambda *args: {"status": "ready", "rows": []})
    monkeypatch.setattr(execution, "validate_backend", lambda *args: {})
    monkeypatch.setattr(
        research_workspace,
        "collect_workspace",
        lambda payload, emit: {"sources": [], "gaps": [], "data_source": "Test observations", "is_mock": True},
    )

    def generate(prompt, payload, config, emit):
        entered.set()
        while not payload["_cancelled"]():
            sleep(0.02)
        stopped.set()
        raise InterruptedError("Test CLI cancellation")

    monkeypatch.setattr(execution, "generate_text", generate)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang', 'en')")
        try:
            page.goto(
                cli_command.base_url + "/app/?module=market&view=analysis&tab=quotes", wait_until="domcontentloaded"
            )
            frame = page.frame_locator("iframe.workspace-frame.active")
            refresh = frame.locator('#research-workspace-actions [data-research-refresh="market-quotes-refresh"]')
            expect(refresh).to_be_visible(timeout=90000)
            frame.locator("#research-workspace-actions .page-report-action").click()
            analysis = frame.frame_locator("#market-ai-frame")
            analysis.locator("#backend").select_option("codex")
            analysis.locator('[data-task="market_overview"]').click()
            assert entered.wait(10)
            if navigate_before_cancel:
                frame.locator('#market-analysis-tabs [data-tab-id="news"]').click()
                expect(frame.locator("#news-category")).to_be_visible()
                frame.locator("#research-workspace-actions .page-report-action").click()
            analysis.locator("#cancel").click()
            assert stopped.wait(8)
            expect(analysis.locator("#status")).to_contain_text("Cancelled", timeout=10000)
            analysis.locator("#return").click()
            frame.locator('#market-analysis-tabs [data-tab-id="quotes"]').click()
            expect(refresh).to_be_visible()
        finally:
            browser.close()
