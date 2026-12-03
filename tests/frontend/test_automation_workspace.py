"""Browser coverage for the scheduled jobs, mobile settings and AI draft flow."""

import json
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from src.agent.llm_client import LLMClient
from src.core.repository import Repository


def test_automation_links_and_ai_draft_can_be_used_from_both_workspaces(cli_command, monkeypatch, tmp_path):
    reply = {
        "name": "Morning news",
        "job_type": "news_fetch",
        "cadence": "daily",
        "hour": 9,
        "minute": 0,
        "weekday": None,
        "interval_minutes": None,
    }
    monkeypatch.setattr(LLMClient, "complete", lambda *args, **kwargs: {"text": json.dumps(reply)})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1450, "height": 1000})
            base = cli_command.base_url
            legacy = page.request.get(base + "/app/admin/?view=jobs&job_id=5", max_redirects=0)
            assert parse_qs(urlsplit(legacy.headers["location"]).query)["module"] == ["automation"]
            page.goto(base + "/app/?module=automation&view=jobs", wait_until="commit", timeout=90000)
            frame = page.frame_locator("iframe.workspace-frame.active")
            frame.get_by_text("AI 配置定时任务", exact=True).click(timeout=90000)
            frame.get_by_label("用自然语言描述任务").fill("Collect news at 9:00 every day")
            frame.get_by_role("button", name="生成任务草稿").click()
            save = frame.get_by_role("button", name="确认保存为停用任务")
            expect(save).to_be_enabled(timeout=20000)
            assert Repository().db.scalar("SELECT COUNT(*) FROM scheduled_jobs") == 0
            save.click()
            expect(frame.get_by_text("定时任务 #1 已保存，状态为停用。", exact=True)).to_be_visible(timeout=20000)
            job = Repository().get("scheduled_jobs", 1)
            assert job["enabled"] == 0
            assert job["cron_expr"] == "0 1 * * *"
            expect(frame.get_by_role("button", name="删除", exact=True)).to_have_count(0)
            page.screenshot(path=str(tmp_path / "automation-jobs.png"))
            page.locator("#workspace-notification-toggle").click()
            page.get_by_role("button", name="手机推送设置").click()
            expect(frame.get_by_role("button", name="微信扫码登录")).to_be_visible(timeout=25000)
            page.screenshot(path=str(tmp_path / "mobile-notifications.png"))
            page.goto(base + "/app/?module=ai&view=main", wait_until="commit", timeout=90000)
            frame.get_by_role("button", name="自动化", exact=False).click(timeout=90000)
            frame.get_by_text("AI 配置定时任务", exact=True).click()
            expect(frame.get_by_role("button", name="生成任务草稿")).to_be_visible()
        finally:
            browser.close()
