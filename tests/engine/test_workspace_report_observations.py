"""Rendered report evidence follows the selected research preset."""

import re

import pytest

from src.api.routes.research_workspace import _reported_usage
from src.engine.insights.page_analysis import settings
from src.engine.insights.rendering import render_report
from src.engine.insights.research_workspace import guide_preset

_FIRST = "2026-04-01"
_LAST = "2026-07-01"


def observation(kind):
    prices = [
        {"date": _FIRST, "close": 10, "open": 9, "high": 11, "low": 8, "volume": 100},
        {"date": _LAST, "close": 12, "open": 10, "high": 12, "low": 10, "volume": 200},
    ]
    news = [
        {"published_at": _FIRST, "title": "公开的公司公告", "url": "https://example.com/a"},
        {"published_at": _LAST, "title": "<b>第二篇公告</b>", "url": "javascript:alert(1)"},
    ]
    quote = {"snapshot": [{"name": "基准指数", "change_pct": 1.2}]}
    return {
        "index_history": {"series": [{"label": "基准指数", "observations": prices}]},
        "indices": quote,
        "macro": {
            "series": {
                "pmi": [
                    {"observation_date": _FIRST, "label": "制造业 PMI", "unit": "index", "value": 49.5},
                    {"observation_date": _LAST, "label": "制造业 PMI", "unit": "index", "value": 50.1},
                ]
            },
        },
        "sectors": quote,
        "market_news": news,
        "reports": [
            {"publish_date": _FIRST, "title": "机构摘要", "summary": "披露材料", "link": "https://example.com/r"}
        ],
        "company": quote,
        "financials": {
            "periods": [
                {"report_period": _FIRST, "metrics": {"revenue": 100, "revenue_quarter": 100}},
                {"report_period": _LAST, "metrics": {"revenue": 250, "revenue_quarter": 150}},
            ]
        },
        "price_history": {"chart_bars": prices},
        "stock_news": news,
    }[kind]


@pytest.mark.parametrize(
    ("task", "marker", "minimum_charts"),
    [
        ("market_overview", "宏观指标概览", 3),
        ("market_themes", "收录新闻按日期统计", 2),
        ("market_news", "按日期查看来源", 1),
        ("market_documents", "机构摘要", 0),
        ("stock_fundamentals", "财务数据", 1),
        ("stock_technical", "日线走势", 1),
        ("stock_news", "公开的公司公告", 0),
    ],
)
def test_workspace_presets_render_utf8_evidence(task, marker, minimum_charts):
    preset = guide_preset(task)
    config = settings(preset, "zh")
    sources = [
        {"id": f"E{index}", "data_source": "Fixture", "kind": kind, "data": observation(kind)}
        for index, kind in enumerate(preset["sources"], 1)
    ]
    report = {
        "title": "研究报告",
        "summary": "关键信息",
        "risks": [],
        "missing": [],
        "sections": [
            {"heading": title, "paragraphs": ["可追溯的正文"], "source_ids": ["E1"]}
            for title in config["tasks"]["page_analysis"]["sections"]
        ],
    }
    evidence = {"sources": sources, "data_source": "Fixture", "gaps": [], "is_mock": True}
    run = {"request": {"language": "zh", "market": "CN", "start_date": _FIRST, "end_date": _LAST}}
    html = render_report(report, evidence, run, config)
    assert marker in html
    assert 'charset="utf-8"' in html
    assert "市场有风险" in html
    assert 'href="#E1"' in html
    assert len(re.findall(r'<div[^>]+class="plotly-graph-div"', html)) >= minimum_charts
    assert 'href="javascript:' not in html
    assert "<b>第二篇公告</b>" not in html


def test_report_usage_preserves_actual_units_and_missing_cost():
    events = [
        {"kind": "usage", "data": {"tokens": {"input_tokens": 100, "output_tokens": 13}, "reported_cost": 0}},
        {"kind": "usage", "data": {"tokens": {"input_tokens": 25, "output_tokens": 9}, "reported_cost": None}},
    ]
    assert _reported_usage(events[:1])["reported_usd"] == 0
    assert _reported_usage(events) == {
        "calls": 2,
        "tokens": {"input_tokens": 125, "output_tokens": 22},
        "reported_usd": None,
    }
