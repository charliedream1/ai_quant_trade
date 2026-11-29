"""Stock trend board ranking and industry filtering."""

from types import SimpleNamespace

import pandas as pd

from src.frontend.service import stock_research


def test_stock_trend_board_modes_and_filtering(monkeypatch):
    universe = [
        {"symbol": "600519", "name": "贵州茅台"},
        {"symbol": "000001", "name": "平安银行"},
        {"symbol": "600036", "name": "招商银行"},
    ]
    quotes = [
        {
            "symbol": "600519",
            "name": "贵州茅台",
            "industry": "白酒",
            "latest_price": 1500,
            "change_pct": 8,
            "amount": 90,
        },
        {
            "symbol": "000001",
            "name": "平安银行",
            "industry": "银行",
            "latest_price": 12,
            "change_pct": -4,
            "amount": 120,
        },
        {
            "symbol": "600036",
            "name": "招商银行",
            "industry": "银行",
            "latest_price": 40,
            "change_pct": 5,
            "amount": 180,
        },
    ]
    data = SimpleNamespace(stock_quotes=lambda symbols: quotes)
    master = SimpleNamespace(search=lambda query, market, limit: universe)
    monkeypatch.setattr(stock_research, "DataSourceManager", lambda: data)
    monkeypatch.setattr(stock_research, "SecurityMasterService", lambda: master)
    monkeypatch.setattr(stock_research, "current_market", lambda: "CN")
    monkeypatch.setattr(stock_research, "resolve_stock_symbol", lambda value, field: "600519")
    service = stock_research.StockResearchMixin()

    status, frame, figure = service.stock_trend_board("600519", "gainers", "", 20)
    assert isinstance(frame, pd.DataFrame)
    assert list(frame["代码"]) == ["600519", "600036", "000001"]
    assert "个股涨幅榜" in status and len(figure.data) == 1

    _, filtered, _ = service.stock_trend_board("600519", "leaders", "银行", 20)
    assert set(filtered["代码"]) == {"000001", "600036"}

    _, declining, _ = service.stock_trend_board("600519", "decliners", "", 20)
    assert declining.iloc[0]["代码"] == "000001"
