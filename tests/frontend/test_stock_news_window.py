"""Company news honors the selected inclusive publication window."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from src.frontend.service import stock_research


def test_default_and_custom_stock_news_dates(monkeypatch):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).replace(hour=12)
    rows = [
        {"title": name, "published_at": (today - timedelta(days=days)).isoformat()}
        for name, days in (("Older", 30), ("Last included day", 29), ("Latest", 0))
    ]
    rows.append({"title": "Unknown date", "published_at": ""})
    data = SimpleNamespace(stock_news_items=lambda code: rows, reports=lambda **kwargs: [])
    monkeypatch.setattr(stock_research, "DataSourceManager", lambda: data)
    monkeypatch.setattr(stock_research, "resolve_stock_symbol", lambda *args: "600519")
    service = stock_research.StockResearchMixin()

    status, news, _ = service.stock_disclosures("600519")
    assert list(news["title"]) == ["Latest", "Last included day"]
    assert (today.date() - timedelta(days=29)).isoformat() in status

    target = (today.date() - timedelta(days=30)).isoformat()
    _, custom, _ = service.stock_disclosures("600519", 7, target, target)
    assert list(custom["title"]) == ["Older"]
