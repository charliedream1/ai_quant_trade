"""Accounting periods and source semantics are checked independently of models."""

import copy
from threading import Event

import pytest
from playwright.sync_api import expect, sync_playwright

from src.core.page_work import context
from src.data.economics import EconomicDataSource
from src.engine.economics.calculations import financial_periods, growth, numeric, statement_index
from src.frontend import page_reads
from src.frontend.service_dispatch import CallbackServices


def test_balance_sheet_is_visible_before_other_financial_sources(cli_command, observations, monkeypatch):
    release = Event()
    original_read = page_reads.read

    def fetch(_, name, *, symbol="", refresh=False):
        if name != "balance":
            assert release.wait(30)
        return observations[name]

    def read_local(name, args, kwargs):
        if name == "economic_load":
            with context(None):
                return CallbackServices().economic_load(*args, **kwargs)
        return original_read(name, args, kwargs)

    monkeypatch.setattr(EconomicDataSource, "fetch", fetch)
    monkeypatch.setattr(page_reads, "read", read_local)
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
        try:
            page.goto(
                cli_command.base_url + "/app/?module=market&view=stock&tab=financials&symbol=600519",
                wait_until="domcontentloaded",
            )
            frame = page.frame_locator("iframe.workspace-frame.active")
            load = frame.locator("#fundamentals-load")
            expect(load).to_be_visible(timeout=90000)
            frame.locator("#financial-analysis-sections").get_by_text("资产负债表", exact=True).click()
            load.click()
            expect(frame.locator("#financial-statement-status")).to_contain_text("其他财务来源仍在加载", timeout=15000)
            expect(frame.locator("#financial-statement-details")).to_contain_text("总资产")
            assert not release.is_set()
            release.set()
            expect(frame.locator("#fundamentals-status")).to_contain_text("快照", timeout=20000)
        finally:
            release.set()


def test_quarter_conversion_ttm_and_yoy(observations):
    rows = financial_periods(observations, "600519", False)
    assert rows[1]["metrics"]["revenue_quarter"] == 150
    assert rows[-1]["metrics"]["revenue_ttm"] == 800
    assert rows[-1]["metrics"]["profit_ttm"] == 80
    assert rows[-1]["metrics"]["revenue_yoy"] == 100
    assert rows[-1]["metrics"]["roe"] == 3
    assert rows[-1]["metrics"]["known_debt_components"] == 23
    assert "not_total" in rows[-1]["statuses"]["known_debt_components"]


def test_incomplete_quarters_never_become_complete_ttm(observations):
    for source in observations.values():
        source["rows"] = [row for row in source["rows"] if row["REPORT_DATE"] != "2024-06-30"]
    rows = financial_periods(observations, "600519", False)
    assert rows[-1]["metrics"]["revenue_ttm"] is None
    assert rows[1]["metrics"]["revenue_quarter"] is None


@pytest.mark.parametrize(("base", "status"), [(0, "zero_base"), (-10, "loss_base"), (None, "missing")])
def test_zero_loss_and_missing_growth_bases(base, status):
    assert growth(20, base) == (None, status)


def test_industry_specific_metrics_are_not_fabricated(observations):
    row = financial_periods(observations, "600519", True)[-1]
    assert row["metrics"]["gross_margin"] is None
    assert row["metrics"]["roe"] is None
    assert row["metrics"]["known_debt_components"] is None


@pytest.mark.parametrize(
    ("key", "value"), [("SECURITY_CODE", "000001"), ("CURRENCY", "USD"), ("REPORT_DATE", "2024-02-29")]
)
def test_foreign_security_currency_and_nonquarter_dates_fail(observations, key, value):
    source = copy.deepcopy(observations["income"])
    source["rows"][0][key] = value
    with pytest.raises(ValueError):
        statement_index(source, "600519")


@pytest.mark.parametrize("value", [None, "-", True, "nan", "Infinity"])
def test_missing_and_nonfinite_values_remain_unknown(value):
    assert numeric(value) is None
