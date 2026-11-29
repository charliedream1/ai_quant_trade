"""The stock analysis trend board stays usable in the browser."""

from playwright.sync_api import expect, sync_playwright


def test_stock_trend_board_browser(cli_command, tmp_path):
    with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.add_init_script("try { localStorage.setItem('all-in-one-ui-lang','zh'); } catch {}")
        page.goto(cli_command.base_url + "/app/?module=market&view=stock&tab=technical", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        expect(frame.locator("#stock-technical-load")).to_be_visible(timeout=90000)
        frame.get_by_text("涨跌榜、龙头榜与趋势榜", exact=True).click()
        frame.locator("#stock-trend-ranking input").click()
        frame.get_by_role("option", name="龙头榜", exact=True).click()
        frame.locator("#stock-trend-industry textarea").fill("银行")
        frame.locator("#stock-trend-load").click()
        expect(frame.locator("#stock-trend-status")).to_contain_text("个股龙头榜", timeout=60000)
        expect(frame.locator("#stock-trend-table [data-row='0']").first).to_be_visible(timeout=60000)
        expect(frame.locator("#stock-trend-plot .js-plotly-plot")).to_be_visible(timeout=60000)
        page.screenshot(path=str(tmp_path / "stock-trend-board.png"))
