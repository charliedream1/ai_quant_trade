"""Exercise source import, recipe selection and actual execution in a real browser."""

import json
import re

from playwright.sync_api import expect, sync_playwright


def verify_browser(client, base_url, cfg, output, expected):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1100})
            page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
            page.goto(base_url + "/app/?module=strategy&view=workshop", wait_until="domcontentloaded")
            frame = page.frame_locator("iframe.workspace-frame.active")
            frame.get_by_text("策略历史资料与来源", exact=True).click(timeout=90000)
            frame.locator("#pipeline-research-file input[type=file]").set_input_files(
                str((output / "stocks-bundle.json").resolve())
            )
            frame.locator("#pipeline-research-import").click()
            expect(frame.locator("#pipeline-research-coverage")).to_contain_text("snapshot_id", timeout=30000)
            page.screenshot(path=str(output / "actual-source-import.png"))
            frame.get_by_role("listbox", name="预置方案", exact=True).click()
            frame.get_by_role("option", name="预置 / 历史财务质量", exact=True).click()
            frame.get_by_role("button", name="载入方案", exact=True).click()
            expect(frame.locator(".graph-breadcrumb button").first).to_have_text("历史财务质量", timeout=30000)
            frame.get_by_role("listbox", name="运行模式", exact=True).click()
            frame.get_by_role("option", name="纯量化回测", exact=True).click()
            frame.get_by_role("textbox", name="股票池代码（逗号分隔；留空使用方案默认）", exact=True).fill(
                ",".join(cfg["stock_symbols"])
            )
            frame.get_by_text("日期、模型与模拟账户", exact=True).click()
            frame.get_by_role("textbox", name="开始日期", exact=True).fill(cfg["start_date"])
            frame.get_by_role("textbox", name="截止日期（留空为今天）", exact=True).fill(cfg["end_date"])
            frame.get_by_text("交易成本与执行假设", exact=True).click()
            frame.get_by_role("listbox", name="费用方案", exact=True).click()
            frame.get_by_role("option", name="沪深A股成本示例（核对券商费率）", exact=True).click()
            frame.get_by_role("button", name="执行当前方案", exact=True).click()
            expect(frame.get_by_role("textbox", name="实际运行状态", exact=True)).to_have_value(
                re.compile("已完成"), timeout=120000
            )
            run_id = frame.get_by_role("textbox", name="运行ID", exact=True).input_value()
            final = client.get("/api/v1/strategy-pipeline-runs/" + run_id).json()["data"]
            assert final["result"]["is_mock"] is False and final["status"] == "finished"
            assert final["result"]["curve"] == expected["curve"]
            (output / "browser-run.json").write_text(json.dumps(final, ensure_ascii=False), encoding="utf-8")
            frame.locator('iframe[title="策略工坊报告"]').scroll_into_view_if_needed()
            page.screenshot(path=str(output / "actual-financial-backtest.png"))
        finally:
            browser.close()
