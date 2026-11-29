"""Task 8 sidebar routing and editable workflow browser regressions."""

import re

from playwright.sync_api import expect, sync_playwright

from src.agent.skill_runner import workbench
from src.frontend.common.navigation import resolve_destination


def test_legacy_research_routes_keep_their_views():
    assert resolve_destination("market", "analysis", "resources")["view"] == "watchlist"
    assert resolve_destination("market", "analysis", "recommendations") == {
        "module": "market",
        "view": "watchlist",
        "tab": "recommendations",
    }
    assert resolve_destination("strategy", "alpha")["tab"] == "因子挖掘"


def test_workflow_editor_can_save_open_and_run(cli_command, monkeypatch):
    from src.agent.skill_runner import service

    def execute(request, provider, cancelled, emit):
        return {"status": "completed", "parameter": request["kind"]}, None

    monkeypatch.setitem(service.HANDLERS, "insight", execute)
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 1500, "height": 1100})
        page.add_init_script("localStorage.setItem('all-in-one-ui-language','zh')")
        page.goto(cli_command.base_url + "/app/?module=ai&view=workflow", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        expect(frame.get_by_role("tab", name="编辑与运行")).to_be_visible(timeout=90000)
        frame.get_by_role("tab", name="编辑与运行").click()
        frame.get_by_label("工作流名称").fill("Browser workflow")
        frame.get_by_label("添加研究步骤").click()
        frame.get_by_role("option", name="市场复盘", exact=True).click()
        frame.get_by_role("button", name="添加步骤").click()
        frame.get_by_role("button", name="校验步骤").click()
        expect(frame.get_by_text("1 项步骤校验通过")).to_be_visible(timeout=15000)
        frame.get_by_role("button", name="保存新版本").click()
        expect(frame.get_by_label("已保存版本")).to_have_value(re.compile("^Browser workflow"), timeout=10000)
        frame.get_by_role("button", name="打开版本").click()
        frame.get_by_role("button", name="运行选定版本").click()
        expect(frame.get_by_text("completed · 1/1")).to_be_visible(timeout=20000)
        identifier = workbench.catalog("run.json")[0][1]
        assert workbench.status(identifier)["results"][0]["status"] == "completed"


def test_saved_workshop_version_runs_from_sidebar(cli_command):
    from src.strategy.composition.config import template
    from src.strategy.composition.service import PipelineService

    store = PipelineService().store
    draft = store.save_draft(template("rule_trend"))
    version = store.publish(draft["id"], register=False)
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 1500, "height": 1100})
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
        page.goto(
            cli_command.base_url + f"/app/?module=strategy&view=workshop&pipeline_version={version['id']}",
            wait_until="domcontentloaded",
        )
        frame = page.frame_locator("iframe.workspace-frame.active")
        expect(frame.locator(".strategy-graph-app")).to_be_visible(timeout=90000)
        expect(frame.get_by_role("combobox", name="预置方案")).to_have_value(re.compile("v1"), timeout=20000)
        frame.get_by_role("button", name="回测已保存版本", exact=True).click()
        frame.locator("#workshop-range-start input").first.fill("2026-05-01")
        frame.locator("#workshop-range-end input").first.fill("2026-06-19")
        frame.get_by_role("button", name="执行当前方案", exact=True).click()
        status = frame.get_by_role("textbox", name="实际运行状态", exact=True)
        expect(status).to_have_value(re.compile("已完成"), timeout=90000)
        run_id = frame.get_by_role("textbox", name="运行ID", exact=True).input_value()
        run = store.run(run_id)
        assert run["version_id"] == version["id"] and run["status"] == "finished"
        assert run["request"]["start_date"] == "2026-05-01"
        assert run["request"]["end_date"] == "2026-06-19"


def test_pool_to_screening_and_qlib_lab_routes(cli_command):
    from src.engine.market.resource_pool import ResourcePoolService

    service = ResourcePoolService()
    pool = service.create_pool("Task 8 browser pool")
    service.add_symbols(pool["id"], "600519")
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
        page.goto(
            cli_command.base_url + "/app/?module=market&view=analysis&tab=resources",
            wait_until="domcontentloaded",
        )
        frame = page.frame_locator("iframe.workspace-frame.active")
        selector = frame.locator("#market-resource-pool input")
        expect(selector).to_be_visible(timeout=90000)
        frame.locator("#research-panel-resources").get_by_role("button", name="刷新", exact=True).click()
        selector.click()
        frame.get_by_role("option", name="Task 8 browser pool", exact=True).click()
        frame.get_by_role("link", name="用此资源池选股", exact=True).click()
        expect(frame.locator("#screening-universe textarea")).to_have_value("600519", timeout=30000)
        page.goto(cli_command.base_url + "/app/?module=strategy&view=qlib", wait_until="domcontentloaded")
        expect(frame.get_by_role("button", name="开始训练")).to_be_visible(timeout=90000)
        frame.get_by_role("tab", name="信号回测", exact=True).click()
        expect(frame.get_by_role("button", name="运行回测", exact=True)).to_be_visible()
        frame.get_by_role("button", name="刷新目录与历史").click()
        expect(frame.locator("#qlib-lab-status")).to_contain_text("Qlib", timeout=30000)
