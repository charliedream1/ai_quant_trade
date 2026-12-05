"""Every mapped view offers its scoped task without running a model on entry."""

from playwright.sync_api import expect, sync_playwright

from src.core.page_analysis_snapshot import analysis_config
from src.frontend.common.navigation import navigation_config


def test_all_registered_view_tasks_mount_without_generation(cli_command, monkeypatch, tmp_path):
    from src.engine.insights import execution

    called = []
    monkeypatch.setattr(execution, "generate_text", lambda *args: called.append(True))
    routes = {}
    for row in analysis_config()["presets"].values():
        if not row.get("show_panel", True):
            continue
        routes.setdefault((row["module"], row["views"][0]), row["label"])
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1500, "height": 1050})
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang', 'en')")
        try:
            previous = None
            for (module, scope), label in routes.items():
                view, _, tab = scope.partition("/")
                group = navigation_config()["tab_groups"].get(f"{module}/{view}")
                if previous is None:
                    page.goto(
                        cli_command.base_url + f"/app/?module={module}&view={view}&tab={tab}",
                        wait_until="domcontentloaded",
                    )
                elif previous != (module, view):
                    if previous[0] != module:
                        page.locator(f'[data-workspace-module="{module}"]').click()
                    destination = page.locator(f'[data-workspace-view-module="{module}"][data-workspace-view="{view}"]')
                    if destination.count():
                        destination.click()
                    else:
                        page.goto(
                            cli_command.base_url + f"/app/?module={module}&view={view}&tab={tab}",
                            wait_until="domcontentloaded",
                        )
                previous = (module, view)
                frame = page.frame_locator("iframe.workspace-frame.active")
                if group:
                    selected_tab = frame.locator(f'#{group["id"]} [data-tab-id="{tab}"]')
                    selected_tab.click(timeout=90000)
                    expect(selected_tab).to_have_attribute("aria-selected", "true")
                    action = frame.locator("#research-workspace-actions .page-report-action")
                    if module == "market" and view == "analysis":
                        action.click(timeout=90000)
                        panel = frame.frame_locator("#market-ai-frame")
                        expect(panel.locator("#tasks button").first).to_be_visible(timeout=20000)
                        expect(panel.locator("#return")).to_be_visible()
                        panel.locator("#return").click()
                        assert called == []
                        continue
                    if module == "market" and view == "stock":
                        with page.expect_popup() as opened:
                            action.click(timeout=90000)
                        report_page = opened.value
                        expect(report_page.locator("#tasks button").first).to_be_visible(timeout=20000)
                        assert called == []
                        report_page.close()
                        continue
                    action.click(timeout=90000)
                else:
                    page.locator("#workspace-page-report").click(timeout=90000)
                panel = frame.locator("#page-skill-panel")
                options = panel.get_by_text("Analysis options", exact=True).or_(
                    panel.get_by_text("分析选项", exact=True)
                )
                expect(options, f"Report options for {module}/{scope}").to_be_visible(timeout=25000)
                options.click()
                expect(frame.locator("#page-skill-task input")).to_have_value(label, timeout=20000)
                assert called == []
            page.screenshot(path=str(tmp_path / "page-analysis-route-matrix.png"))
        finally:
            browser.close()
