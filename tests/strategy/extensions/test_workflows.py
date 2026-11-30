"""Shared strategy templates, imports and real local API/CLI/browser execution."""

import json
import re
from copy import deepcopy

import pytest
from playwright.sync_api import expect, sync_playwright

from src.strategy.composition.config import template
from src.strategy.composition.service import PipelineService

ETF_NAMES = ["510300", "511010", "518880", "511880"]
STOCK_NAMES = ["600519", "000858", "000001"]


def request_for(name, bundle, identifier):
    definition = deepcopy(template(name))
    symbols = (
        STOCK_NAMES
        if name.startswith("financial_") or name in {"index_enhancement", "sector_breadth_rotation"}
        else ETF_NAMES
    )
    definition["universe"] = {"symbols": symbols}
    if name == "index_enhancement":
        definition["portfolio"]["params"].update(window=40, min_observations=20)
    return {
        "definition": definition,
        "mode": "backtest",
        "market": "CN",
        "agent_mode": "off",
        "start_date": bundle["history"][symbols[0]][135]["date"],
        "end_date": bundle["history"][symbols[0]][-1]["date"],
        "snapshot_id": identifier,
        "execution_costs": {"profile": "inherit", "validation_mode": "strict"},
    }


@pytest.mark.parametrize(
    "name",
    [
        "etf_cross_asset_rotation",
        "etf_risk_allocation",
        "etf_volatility_overlay",
        "sector_etf_rotation",
        "sector_breadth_rotation",
        "financial_quality",
        "financial_value",
        "financial_dividend",
        "index_enhancement",
    ],
)
def test_all_new_strategy_recipes_execute_on_dated_fixture(client, research_bundle, imported_research, name):
    payload = request_for(name, research_bundle, imported_research["snapshot_id"])
    service = PipelineService()
    run = service.start(payload)
    final = list(service.follow(run["id"]))[-1]["run"]
    assert final["status"] == "finished", final.get("result")
    result = final["result"]
    assert not result["decision_errors"]
    assert result["metrics"]["benchmark_label"].endswith("benchmark")
    assert len(result["curve"]["equity"]) > 20
    assert result["snapshot_id"] == imported_research["snapshot_id"]
    assert result["is_mock"] is True
    assert sum(result["targets"].values()) <= 1 + 1e-8
    assert any(row.get("status") == "filled" for row in result["orders"]), result["orders"][:5]


def test_research_cli_import_and_inspection(cli_command, research_bundle, tmp_path):
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"bundle": research_bundle}), encoding="utf-8")
    imported = cli_command("pipeline", "research-import", "--file", str(path))["data"]
    assert cli_command("pipeline", "research-inspect", imported["snapshot_id"])["data"] == imported


def test_browser_imports_research_and_binds_snapshot(client, cli_command, research_bundle, tmp_path):
    path = tmp_path / "research.json"
    path.write_text(json.dumps(research_bundle), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1500, "height": 1100})
            page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
            page.goto(cli_command.base_url + "/app/?module=strategy&view=workshop", wait_until="domcontentloaded")
            frame = page.frame_locator("iframe.workspace-frame.active")
            frame.get_by_text("策略历史资料与来源", exact=True).click(timeout=90000)
            frame.locator("#pipeline-research-file input[type=file]").set_input_files(str(path))
            frame.locator("#pipeline-research-import").click()
            expect(frame.locator("#pipeline-research-coverage")).to_contain_text("snapshot_id", timeout=30000)
            page.screenshot(path=str(tmp_path / "research-import.png"))
            frame.get_by_role("listbox", name="预置方案", exact=True).click()
            frame.get_by_role("option", name="预置 / 历史财务质量", exact=True).click()
            frame.get_by_role("button", name="载入方案", exact=True).click()
            expect(frame.locator(".graph-breadcrumb button").first).to_have_text("历史财务质量", timeout=30000)
            frame.get_by_role("listbox", name="运行模式", exact=True).click()
            frame.get_by_role("option", name="纯量化回测", exact=True).click()
            frame.get_by_role("textbox", name="股票池代码（逗号分隔；留空使用方案默认）", exact=True).fill(
                ",".join(STOCK_NAMES)
            )
            frame.get_by_text("日期、模型与模拟账户", exact=True).click()
            frame.get_by_role("textbox", name="开始日期", exact=True).fill(
                research_bundle["history"][STOCK_NAMES[0]][135]["date"]
            )
            frame.get_by_role("textbox", name="截止日期（留空为今天）", exact=True).fill(
                research_bundle["history"][STOCK_NAMES[0]][-1]["date"]
            )
            frame.get_by_role("button", name="执行当前方案", exact=True).click()
            expect(frame.get_by_role("textbox", name="实际运行状态", exact=True)).to_have_value(
                re.compile("已完成"), timeout=90000
            )
            run_id = frame.get_by_role("textbox", name="运行ID", exact=True).input_value()
            result = client.get("/api/v1/strategy-pipeline-runs/" + run_id).json()["data"]
            assert result["status"] == "finished" and result["result"]["is_mock"] is True
            assert result["result"]["metrics"]["benchmark_label"].endswith("benchmark")
            frame.locator('iframe[title="策略工坊报告"]').scroll_into_view_if_needed()
            page.screenshot(path=str(tmp_path / "financial-strategy-report.png"))
        finally:
            browser.close()
