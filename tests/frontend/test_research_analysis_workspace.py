"""Full-page report controls, download, storage and browser ownership."""

import json
from threading import Event
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from src.api.routes import research_workspace
from src.engine.insights import execution
from src.engine.insights.store import InsightStore


def test_report_from_market_button_has_dated_evidence_and_private_artifact(cli_command, tmp_path, monkeypatch):
    root = tmp_path / "exported"
    monkeypatch.setenv("ALL_IN_ONE_RESEARCH_OUTPUT_ROOT", str(root))
    monkeypatch.setattr(research_workspace, "executable", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "version", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "workbuddy_paths", lambda: (None, None, None))
    monkeypatch.setattr(research_workspace, "check_workbuddy_login", lambda *_: None)
    monkeypatch.setattr(
        research_workspace,
        "discover",
        lambda backend, *_: {
            "status": "ready",
            "rows": [
                {"id": "hy4flash-free", "name": "Hunyuan", "rate": {"kind": "free"}}
                if backend == "workbuddy"
                else {"id": "verified-model", "name": "Verified model", "billing": "Test", "efforts": ["high"]}
            ],
        },
    )
    monkeypatch.setattr(execution, "validate_backend", lambda *args: {})
    monkeypatch.setattr(
        research_workspace,
        "collect_workspace",
        lambda payload, emit: {
            "market": payload["market"],
            "data_source": "Test source",
            "is_mock": True,
            "gaps": [],
            "sources": [{"id": "E1", "kind": "indices", "data": [], "data_source": "Test source"}],
        },
    )
    generated, resume = Event(), Event()

    calls = []

    def generate(prompt, payload, config, emit):
        calls.append(payload["page_task"])
        assert "2026-11-12" in prompt
        assert "_workspace_owner" not in prompt
        assert payload["model_name"] == "verified-model"
        assert payload["reasoning_effort"] == "high"
        assert payload["access_mode"] == "workspace-write"
        emit("process", "CLI verifier is running")
        emit("message", "CLI response started · token=fixture-token-should-be-redacted")
        generated.set()
        assert resume.wait(10)
        return json.dumps(
            {
                "title": "Market report",
                "summary": "Observed indices",
                "risks": [],
                "missing": [],
                "sections": [
                    {"heading": heading, "paragraphs": ["Market evidence"], "source_ids": ["E1"]}
                    for heading in config["tasks"]["page_analysis"]["sections"]
                ],
            }
        )

    monkeypatch.setattr(execution, "generate_text", generate)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1400, "height": 950})
        page = context.new_page()
        page.goto(cli_command.base_url + "/app/?module=market&view=analysis&tab=quotes", wait_until="domcontentloaded")
        market_frame = page.frame_locator("iframe.workspace-frame.active")
        expect(market_frame.locator("#research-workspace-actions .page-report-action")).to_be_visible(timeout=90000)
        starting_url = page.url
        parent_menu = page.locator("[data-workspace-module='simulation']")
        parent_menu.click()
        expect(parent_menu).to_have_attribute("aria-expanded", "true")
        expect(page.locator("[data-workspace-view-module='simulation'][data-workspace-view='paper']")).to_be_visible()
        expect(page).to_have_url(starting_url)
        parent_menu.click()
        expect(parent_menu).to_have_attribute("aria-expanded", "false")
        expect(page).to_have_url(starting_url)
        market_frame.locator("#research-workspace-actions .page-report-action").click(timeout=90000)
        analysis = market_frame.frame_locator("#market-ai-frame")
        assert len(context.pages) == 1
        expect(analysis.locator("#backend")).to_have_value("workbuddy")
        expect(analysis.locator("#model")).to_have_value("hy4flash-free")
        analysis.locator("#backend").select_option("codex")
        expect(analysis.locator("#model option[value=verified-model]")).to_have_count(1)
        assert not generated.is_set()
        analysis.locator("#model").select_option("verified-model")
        analysis.locator("#effort").select_option("high")
        analysis.locator("#permission").select_option("workspace-write")
        analysis.locator("#start").fill("2026-11-12")
        analysis.locator("#end").fill("2026-11-19")
        analysis.locator("#directory").fill("trial")
        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith("/runs")
        ) as outcome:
            analysis.locator('[data-task="market_overview"]').click()
        assert outcome.value.status == 202, outcome.value.text()
        run_id = outcome.value.json()["run_id"]
        assert generated.wait(10)
        expect(analysis.locator("#cancel")).to_be_visible()
        expect(analysis.locator("#events")).to_contain_text("CLI verifier is running")
        expect(analysis.locator("#events")).to_contain_text("token=<configured>")
        expect(analysis.locator("#events")).not_to_contain_text("fixture-token-should-be-redacted")
        expect(analysis.locator("#tasks button:disabled")).to_have_count(4)
        analysis.locator("#tasks button").first.dispatch_event("click")
        assert len(calls) == 1
        resume.set()
        expect(analysis.frame_locator("#report").get_by_role("heading", name="Market report")).to_be_visible(
            timeout=20000
        )
        expect(analysis.locator("#download")).to_be_visible()
        analysis.locator("#zoom-in").click()
        expect(analysis.locator("#zoom-reset")).to_have_text("110%")
        analysis.locator("#zoom-reset").click()
        expect(analysis.locator("#zoom-reset")).to_have_text("100%")
        analysis.locator("#zoom-out").click()
        expect(analysis.locator("#zoom-reset")).to_have_text("90%")
        analysis.locator("#report-fullscreen").click()
        expect(analysis.locator("#report-fullscreen")).to_have_attribute("aria-pressed", "true")
        analysis.locator("#report-fullscreen").click()
        expect(analysis.locator("#report-fullscreen")).to_have_attribute("aria-pressed", "false")
        page.locator("#app-theme-toggle").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        expect(analysis.locator("html")).to_have_attribute("data-theme", "dark")
        tasks = analysis.locator("#tasks button").evaluate_all("buttons => buttons.map(button => button.dataset.task)")
        assert len(tasks) == 4
        for task in tasks:
            if task == "market_overview":
                continue
            with page.expect_response(
                lambda response: response.request.method == "POST" and response.url.endswith("/runs")
            ) as additional:
                analysis.locator(f'[data-task="{task}"]').click()
            assert additional.value.status == 202, additional.value.text()
            expect(analysis.locator("#download")).to_be_visible(timeout=20000)
        assert sorted(calls) == sorted(tasks)
        assert (root / "trial" / run_id / "report.html").is_file()
        outsider = playwright.request.new_context(
            base_url=cli_command.base_url, extra_http_headers={"X-Research-Workspace": "0" * 32}
        )
        assert outsider.get(f"/api/v1/research-analysis/runs/{run_id}/html").status == 404
        assert outsider.get(f"/api/v1/insights/runs/{run_id}").status == 404
        outsider.dispose()
        page.screenshot(path=str(tmp_path / "market-analysis.png"), full_page=True)
        with page.expect_popup() as stock_opened:
            page.goto(
                cli_command.base_url + "/app/?module=market&view=stock&tab=technical&symbol=600519",
                wait_until="domcontentloaded",
            )
            page.frame_locator("iframe.workspace-frame.active").locator(
                "#research-workspace-actions .page-report-action"
            ).click(timeout=90000)
        stock = stock_opened.value
        expect(stock.locator("#context")).to_contain_text("600519")
        expect(stock.locator('[data-task="stock_technical"]')).to_be_visible()
        stock.screenshot(path=str(tmp_path / "stock-analysis.png"), full_page=True)

        def unavailable_login(*_):
            raise ValueError("Fixture login unavailable")

        monkeypatch.setattr(research_workspace, "check_workbuddy_login", unavailable_login)
        page.goto(
            cli_command.base_url + "/app/?module=market&view=analysis&tab=ai-analysis",
            wait_until="domcontentloaded",
        )
        recovered = page.frame_locator("iframe.workspace-frame.active").frame_locator("#market-ai-frame")
        expect(recovered.locator("#backend")).to_have_value("codex", timeout=20000)
        expect(recovered.locator("#tasks button:enabled")).to_have_count(4)
        owner = page.evaluate("localStorage.getItem('aiquant-research-workspace')")
        stale_id = uuid4().hex
        InsightStore().save(
            {
                "run_id": stale_id,
                "status": "running",
                "created_at": "2026-11-20T10:00:00+00:00",
                "request": {
                    "kind": "page_analysis",
                    "page_task": "market_overview",
                    "market": "CN",
                    "backend": "codex",
                    "start_date": "2026-11-12",
                    "end_date": "2026-11-19",
                    "page_inputs": {"symbol": ""},
                    "_workspace_owner": owner,
                },
            }
        )
        page.evaluate("(key) => sessionStorage.setItem('aiquant-analysis-run:market:CN:', key)", stale_id)
        page.route("**/research-analysis/runs?**", lambda route: route.fulfill(status=503, json={}))
        page.route("**/research-analysis/catalog/workbuddy", lambda route: route.fulfill(status=503, json={}))

        def unavailable_catalogue(*_):
            raise TimeoutError("Fixture catalogue timeout")

        monkeypatch.setattr(research_workspace, "discover", unavailable_catalogue)
        page.reload(wait_until="domcontentloaded")
        expect(recovered.locator("#backend")).to_have_value("codex", timeout=20000)
        expect(recovered.locator("#status")).to_contain_text("上次分析已中断")
        expect(recovered.locator("#tasks button:enabled")).to_have_count(4)
        expect(recovered.locator("#model")).to_have_value("")
        expect(recovered.locator("#history")).to_have_text("暂时无法读取报告历史。", use_inner_text=False)
        browser.close()
