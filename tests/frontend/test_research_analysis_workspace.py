"""Full-page report controls, download, storage and browser ownership."""

import json
from threading import Event

from playwright.sync_api import expect, sync_playwright

from src.api.routes import research_workspace
from src.engine.insights import execution


def test_report_from_market_button_has_dated_evidence_and_private_artifact(cli_command, tmp_path, monkeypatch):
    root = tmp_path / "exported"
    monkeypatch.setenv("ALL_IN_ONE_RESEARCH_OUTPUT_ROOT", str(root))
    monkeypatch.setattr(research_workspace, "executable", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "version", lambda backend: "fixture")
    monkeypatch.setattr(research_workspace, "workbuddy_paths", lambda: None)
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

    def generate(prompt, payload, config, _emit):
        assert "Market and macro" in prompt or "market_overview" in prompt
        assert "2026-11-12" in prompt
        assert "_workspace_owner" not in prompt
        assert payload["model_name"] == "verified-model"
        assert payload["reasoning_effort"] == "high"
        assert payload["access_mode"] == "workspace-write"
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
        resume.set()
        expect(analysis.frame_locator("#report").get_by_role("heading", name="Market report")).to_be_visible(
            timeout=20000
        )
        expect(analysis.locator("#download")).to_be_visible()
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
        browser.close()
