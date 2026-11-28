"""On-demand company profile, source coverage and historical risk."""

from html import escape

import pandas as pd

from src.data import DataSourceManager, current_market
from src.data.market_reference import company_disclosure
from src.data.quote_depth import LEVELS
from src.data.symbols import parse_symbol
from src.engine.economics.config import economics_config
from src.engine.market.model_graph.store import GraphStore

from .foundation import NEWS_COLUMNS, resolve_stock_symbol, to_frame
from .home_data import number
from .shared_observations import shared_observation


def matches_security(request, symbol, market):
    if request.get("market") != market or not symbol:
        return False
    target = str(request.get("symbol", "")).strip()
    symbol = str(symbol).strip()
    if target.casefold() == symbol.casefold():
        return True
    try:
        return parse_symbol(target) == parse_symbol(symbol)
    except ValueError:
        return False


class StockResearchMixin:
    def stock_order_book(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        manager = DataSourceManager()
        try:
            quote = {} if manager.is_mock else manager.stock_quote(code)
        except (ValueError, RuntimeError, OSError):
            quote = {}
        book = quote.get("order_book") or {}
        levels = zip(book.get("bid", [{}] * LEVELS), book.get("ask", [{}] * LEVELS), strict=True)
        rows = [
            [level, bid.get("price"), bid.get("size"), ask.get("price"), ask.get("size")]
            for level, (bid, ask) in enumerate(levels, 1)
        ]
        table = pd.DataFrame(rows, columns=["档位", "买价", "买量", "卖价", "卖量"])
        status = f"**{escape(code)}** · 当前来源未提供五档盘口"
        if any(row[1] is not None or row[3] is not None for row in rows):
            unit = "手" if book["size_unit"] == "lots" else "股"
            source = escape(str(quote.get("data_source") or "—"))
            currency = escape(str(quote.get("currency") or "CNY"))
            stamp = escape(str(quote.get("provider_timestamp") or "—"))
            status = f"**{escape(code)}** · {source} · {currency} · 数量单位 {unit} · 报价时间 `{stamp}` · 公开行情快照"
        return status, table.fillna("—")

    def stock_profile(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        manager = DataSourceManager()
        market = current_market()
        disclosure, source = {}, ""
        if manager.mode != "mock":
            try:
                disclosure, source = shared_observation(
                    ["company_disclosure", market, code],
                    lambda: company_disclosure(code, market),
                    max_age_seconds=economics_config()["defaults"]["cache_seconds"],
                )
            except (ValueError, RuntimeError, OSError):
                pass
        try:
            quote = manager.stock_quote(code)
        except (ValueError, RuntimeError, OSError):
            quote = {}
        fields = {
            "证券代码": code,
            "公司名称": disclosure.get("公司全称") or quote.get("name"),
            "市场": market,
            "行业": disclosure.get("所属行业") or quote.get("industry"),
            **disclosure,
            "市盈率": quote.get("pe"),
            "市净率": quote.get("pb"),
            "总市值（报价币种）": quote.get("market_cap"),
            "报价时间": quote.get("updated_at") or quote.get("timestamp"),
            "来源": quote.get("data_source"),
        }
        if not disclosure:
            fields["公司简介"] = "模拟数据源未提供" if manager.mode == "mock" else "来源暂未提供"
        fields["公司资料来源"] = source
        return to_frame([{"指标": key, "数值": value} for key, value in fields.items()])

    def stock_disclosures(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        data = DataSourceManager()
        detail = data.stock_detail(code)
        rows = detail.get("news") or []
        reports = detail.get("reports") or []
        status = f"**{escape(code)}** · {len(rows)} 条资讯 / {len(reports)} 份研报"
        if not rows and not reports:
            status += " · 当前来源无覆盖记录"
        return status, to_frame(rows, NEWS_COLUMNS), to_frame(reports)

    def stock_relationships(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        rows = []
        for scope, label in (("rule_graph_runs", "规则"), ("relation_graph_runs", "模型")):
            for run in GraphStore(scope).history():
                request = run["request"]
                if run["status"] not in {"completed", "partial"} or not matches_security(
                    request, code, current_market()
                ):
                    continue
                rows.append(
                    {
                        "构建方式": label,
                        "截至日期": request.get("as_of") or request.get("date"),
                        "时间": run["created_at"],
                        "状态": run["status"],
                        "编号": run["run_id"],
                    }
                )
        return to_frame(sorted(rows, key=lambda row: row["时间"], reverse=True))

    def stock_risk(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        data = DataSourceManager()
        snapshot = getattr(data, "strategy_snapshot", data.stock_detail)(code)
        bars = sorted(snapshot.get("kline") or [], key=lambda row: row["date"])
        closes = pd.Series([number(row.get("close")) for row in bars], dtype=float).where(lambda values: values > 0)
        valid_dates = [bar["date"] for bar, valid in zip(bars, closes.notna(), strict=True) if valid]
        interval = (
            f"{valid_dates[0]} 至 {valid_dates[-1]} · {len(valid_dates)} 个有效日收盘价"
            if valid_dates
            else "暂无有效日收盘价"
        )
        volatility = closes.pct_change(fill_method=None).std()
        drawdown = (closes / closes.cummax() - 1).min()
        quote = snapshot.get("quote") or {}
        rows = [
            {"指标": "日收益波动率（%）", "数值": number(volatility * 100), "依据": interval},
            {"指标": "区间最大回撤（%）", "数值": number(drawdown * 100), "依据": interval},
            {"指标": "最新换手率（%）", "数值": number(quote.get("turnover_rate")), "依据": quote.get("data_source")},
        ]
        return to_frame(rows).round({"数值": 2})

    def stock_events(self, symbol):
        if current_market() != "CN":
            return "当前市场未配置财报公告日期来源。", to_frame([])
        from src.engine.economics.service import EconomicAnalysis

        code = resolve_stock_symbol(symbol, "股票代码/名称")
        snapshot = EconomicAnalysis().fundamentals(code)
        rows = []
        for period in reversed(snapshot["periods"]):
            dates = {
                (item["statement"], item["announcement_date"])
                for item in period["origins"].values()
                if item.get("announcement_date")
            }
            for statement, announced in sorted(dates, key=lambda entry: entry[1], reverse=True):
                source = snapshot["sources"].get(statement, {})
                rows.append(
                    {
                        "报告期": period["report_period"],
                        "公告日期": announced,
                        "类型": statement,
                        "来源": source.get("source"),
                        "来源链接": source.get("url"),
                    }
                )
        return "以下为来源提供的历史公告日期。" if rows else "当前来源未提供公告日期。", to_frame(rows)
