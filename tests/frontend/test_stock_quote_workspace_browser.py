"""Keep the stock workspace interactive while a rule data source is blocked."""

import sys
from pathlib import Path
from time import monotonic

from playwright.sync_api import expect, sync_playwright

from src.engine.market import rule_graph_jobs
from tests.engine.test_rule_graph_jobs import finished


def test_stock_search_and_stalled_graph(cli_command, monkeypatch, tmp_path):
    worker = Path(__file__).resolve().parents[1] / "engine" / "rule_graph_worker_fixture.py"
    original = rule_graph_jobs.subprocess.Popen
    started = []

    def launch(command, **kwargs):
        if isinstance(command, list) and command[1:3] == ["-m", "src.engine.market.rule_graph_worker"]:
            process = original([sys.executable, str(worker), command[-1]], **kwargs)
            started.append(process)
            return process
        return original(command, **kwargs)

    monkeypatch.setattr(rule_graph_jobs.subprocess, "Popen", launch)
    service = rule_graph_jobs.RuleGraphJobs()
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.add_init_script("try { localStorage.setItem('all-in-one-ui-lang','zh'); } catch {}")
        page.goto(cli_command.base_url + "/app/?module=market&view=stock", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        code = frame.locator("#fundamentals-symbol textarea")
        expect(code).to_be_visible(timeout=90000)
        code.fill("60003")
        expect(frame.get_by_role("option", name="招商银行 · 600036 · SH")).to_be_visible(timeout=10000)
        code.fill("600519")
        expect(frame.locator("#stock-suggestions button").first).to_have_text("贵州茅台 · 600519 · SH")
        code.fill("招行")
        expect(frame.locator("#stock-profile-load")).to_be_visible(timeout=5000)
        expect(frame.get_by_role("option", name="招商银行 · 600036 · SH")).to_be_visible(timeout=10000)
        code.press("ArrowDown")
        code.press("Enter")
        expect(code).to_have_value("600036")
        expect(frame.locator("#stock-security-pending")).to_be_hidden(timeout=10000)
        tabs = frame.locator("#stock-research-tabs")
        tabs.get_by_role("tab", name="技术分析", exact=True).click()
        frame.locator("#stock-technical-load").click()
        expect(frame.locator("#stock-indicator-readings")).to_contain_text("RSI14", timeout=30000)
        notice = frame.locator("#research-panel-technical .investment-risk [lang=zh]")
        notice.scroll_into_view_if_needed()
        expect(notice).to_be_visible()
        tabs.get_by_role("tab", name="关系图谱", exact=True).click()
        start = frame.locator("#rule-graph-start")
        expect(start).to_be_visible(timeout=5000)
        start.click()
        run = frame.locator("#rule-graph-run-id textarea")
        expect(run).not_to_have_value("", timeout=10000)
        identifier = run.input_value()
        status = frame.locator("#rule-graph-status")
        expect(status.locator("progress")).to_be_visible()
        expect(status).to_contain_text("Controlled stalled source", timeout=15000)
        assert page.request.get(cli_command.base_url + "/api/v1/health", timeout=3000).ok
        page.screenshot(path=str(tmp_path / "stalled-rule-graph.png"))
        began = monotonic()
        tabs.get_by_role("tab", name="基本面", exact=True).click()
        expect(frame.locator("#stock-profile-load")).to_be_visible(timeout=5000)
        assert monotonic() - began < 5
        assert finished(service, identifier, 10)["status"] == "cancelled"
        assert started and started[0].poll() is not None

        tabs.get_by_role("tab", name="关系图谱", exact=True).click()
        start.click()
        expect(run).not_to_have_value(identifier, timeout=10000)
        next_run = run.input_value()
        expect(status).to_contain_text("Controlled stalled source", timeout=15000)
        mode = frame.locator('#relation-graph-mode label:has(input[value="model"])')
        mode.click()
        expect(frame.locator("#model-graph-generate")).to_be_visible(timeout=5000)
        assert finished(service, next_run, 10)["status"] == "cancelled"
