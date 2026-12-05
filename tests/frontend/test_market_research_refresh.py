"""Deterministic evidence, keyword mode and stock readout regression checks."""

from datetime import datetime, timezone
from threading import Event

import pytest
from playwright.sync_api import expect, sync_playwright

from src.core.page_analysis_snapshot import _economic_evidence
from src.core.page_work import context
from src.engine.market import NewsAggregator, news_bge
from src.engine.market.news_topics import news_date_bounds
from src.frontend import page_reads
from src.frontend.service.home_views import theme_summary
from src.frontend.service.stock_indicators import indicator_rows
from src.frontend.service_dispatch import CallbackServices


def test_news_date_scope_covers_inclusive_local_calendar_days():
    now = datetime(2026, 12, 4, 17, tzinfo=timezone.utc)
    assert news_date_bounds(None, now=now) == (
        "2026-11-29T00:00:00+08:00",
        "2026-12-05T23:59:59.999000+08:00",
    )
    assert news_date_bounds("custom", "2026-12-04", "2026-12-04", now=now) == (
        "2026-12-04T00:00:00+08:00",
        "2026-12-04T23:59:59.999000+08:00",
    )
    with pytest.raises(ValueError, match="ordered news date range"):
        news_date_bounds("custom", "2026-12-05", "2026-12-04", now=now)


def test_news_query_buttons_share_the_inflight_request(cli_command, monkeypatch):
    entered, unblock = Event(), Event()
    calls = []

    def read_news(*args, **filters):
        calls.append(filters)
        entered.set()
        assert unblock.wait(15)
        return {"items": [], "total": 0}

    monkeypatch.setattr(NewsAggregator, "list_news", read_news)
    read = page_reads.read

    def run_in_test_process(name, args, kwargs):
        if name not in {"news", "refresh_news"}:
            return read(name, args, kwargs)
        with context(None):
            return getattr(CallbackServices(), name)(*args, **kwargs)

    monkeypatch.setattr(page_reads, "read", run_in_test_process)
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(cli_command.base_url + "/app/?module=market&view=analysis&tab=news", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        query = frame.locator("#market-news-query")
        sync = frame.locator("#market-news-sync")
        try:
            expect(query).to_be_visible(timeout=90000)
            expect(frame.locator("#market-news-date-range input")).to_have_value("最近 7 天")
            query.click()
            assert entered.wait(8)
            expect(query).to_have_attribute("aria-busy", "true")
            expect(sync).to_have_attribute("aria-busy", "true")
            query.dispatch_event("click")
            sync.dispatch_event("click")
            unblock.set()
            expect(frame.locator("#market-news-status")).to_contain_text("共找到 0 条新闻", timeout=15000)
            expect(query).not_to_have_attribute("aria-busy", "true")
            assert len(calls) == 1 and calls[0]["start_time"] and calls[0]["end_time"]
            sync.click()
            expect(frame.locator("#market-news-status")).to_contain_text("已同步最新", timeout=15000)
            assert len(calls) == 2
        finally:
            unblock.set()


def test_local_keyword_mode_never_invokes_semantic_backend(monkeypatch):
    items = [{"title": "先进封装设备订单", "source": "Source"}]
    calls = []

    def extract(rows, *, lexical_label):
        calls.append(lexical_label)
        return rows, "Local BERT test"

    monkeypatch.setattr(news_bge, "extract_phrases", extract)
    assert "TF-IDF" in theme_summary(items)
    assert calls == []
    assert "Local BERT test" in theme_summary(items, "semantic")
    assert len(calls) == 1


def test_semantic_extraction_keeps_only_evidenced_phrases(monkeypatch):
    rows = [
        {"keyword": "First phrase", "headline": "An original headline"},
        {"keyword": "Second phrase", "headline": "An original headline"},
    ]
    monkeypatch.setattr(news_bge, "_provider", lambda: ("local", lambda texts: [[0, 1], [1, 0], [1, 0]]))
    result, label = news_bge.extract_phrases(rows, lexical_label="TF-IDF")
    assert label == "本地 BGE 语义抽取"
    assert [item["keyword"] for item in result] == [rows[1]["keyword"], rows[0]["keyword"]]
    assert result[0]["semantic_weight"] > result[1]["semantic_weight"]


def test_macro_report_preserves_latest_rows_for_each_series():
    observations = [
        {"series": series, "observation_date": f"2026-01-{day:02d}", "value": day}
        for series in ("cpi", "pmi")
        for day in range(1, 12)
    ]
    snapshot = {
        "kind": "macro",
        "snapshot_id": "accepted",
        "observations": observations,
        "sources": {"cpi": {"timestamp": "2026-01-12"}},
    }
    result = _economic_evidence(("status", None, "unused chart", snapshot), 3)
    assert result["snapshot_id"] == "accepted" and result["sources"] == snapshot["sources"]
    assert [row["value"] for row in result["recent_observations_by_series"]["pmi"]] == [9, 10, 11]


def test_indicators_explain_trend_and_match_benchmark_dates():
    bars = [{"date": f"D-{day:03d}", "close": 100 + day, "volume": 500} for day in range(70)]
    benchmark = [{**row, "close": 100} for row in bars]
    rows = {row["指标"]: row for row in indicator_rows(bars, benchmark)}
    assert rows["RSI14"]["数值"] == 100
    assert "偏强" in rows["MA20"]["解读"]
    assert rows["60 根 K 线相对上证综合（百分点）"]["数值"] > 0
    assert all(row["数值"] is None for row in indicator_rows(bars[:2]))
