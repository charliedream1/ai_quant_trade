"""On-demand company profile, source coverage and historical risk."""

from datetime import date, datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go

from src.core.exceptions import BusinessError
from src.data import DataSourceManager, SecurityMasterService, current_market
from src.data.market_reference import company_disclosure
from src.data.quote_depth import LEVELS
from src.data.symbols import parse_symbol
from src.engine.economics.config import economics_config
from src.engine.market.model_graph.store import GraphStore
from src.engine.market.news_topics import source_time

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
    def stock_trend_board(self, symbol, ranking="gainers", industry="", limit=20):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        market = current_market()
        data = DataSourceManager()
        candidates = SecurityMasterService().search("", market=market, limit=60)
        symbols = [str(row["symbol"]) for row in candidates if row.get("symbol")]
        if code not in symbols:
            symbols.insert(0, code)
        try:
            quotes = data.stock_quotes(list(dict.fromkeys(symbols))[:60])
        except (ValueError, RuntimeError, OSError):
            quotes = []
            for candidate_symbol in list(dict.fromkeys(symbols))[:20]:
                try:
                    quotes.append(data.stock_quote(candidate_symbol))
                except (ValueError, RuntimeError, OSError):
                    continue
        filter_text = str(industry or "").strip().casefold()
        rows = []
        for quote in quotes:
            item = dict(quote)
            item["industry"] = str(item.get("industry") or "")
            if (
                filter_text
                and filter_text
                not in " ".join(
                    [str(item.get("name") or ""), str(item.get("symbol") or ""), item["industry"]]
                ).casefold()
            ):
                continue
            rows.append(item)
        if not rows:
            return "当前市场没有可用的个股榜单数据。", to_frame([]), go.Figure()
        max_amount = max(float(row.get("amount") or 0) for row in rows) or 1.0
        for row in rows:
            change = float(row.get("change_pct") or 0)
            amount_score = min(float(row.get("amount") or 0) / max_amount, 1.0) * 30
            row["trend_score"] = round(50 + change * 3 + amount_score, 2)
            row["leader_score"] = round(change * 0.65 + amount_score * 0.35, 2)
        if ranking == "decliners":
            rows.sort(key=lambda row: (float(row.get("change_pct") or 0), row["trend_score"]))
            title = "个股跌幅榜"
        elif ranking == "leaders":
            rows.sort(key=lambda row: row["leader_score"], reverse=True)
            title = "个股龙头榜"
        elif ranking == "trend":
            rows.sort(key=lambda row: row["trend_score"], reverse=True)
            title = "个股趋势榜"
        else:
            rows.sort(key=lambda row: float(row.get("change_pct") or 0), reverse=True)
            title = "个股涨幅榜"
        rows = rows[: max(1, min(int(limit or 20), 60))]
        frame = to_frame(
            rows,
            ["symbol", "name", "industry", "latest_price", "change_pct", "amount", "trend_score", "leader_score"],
        )
        frame.columns = ["代码", "名称", "行业", "价格", "涨跌幅", "成交额", "趋势评分", "龙头评分"]
        figure = go.Figure(
            go.Bar(
                x=[float(row.get("change_pct") or 0) for row in rows],
                y=[str(row.get("name") or row.get("symbol")) for row in rows],
                orientation="h",
                marker_color=["#c94a59" if float(row.get("change_pct") or 0) >= 0 else "#2b9b77" for row in rows],
                text=[f"{float(row.get('change_pct') or 0):+.2f}%" for row in rows],
                textposition="outside",
            )
        )
        figure.update_layout(title=title, height=max(320, min(620, 220 + len(rows) * 20)), showlegend=False)
        figure.update_xaxes(title="涨跌幅 (%)", ticksuffix="%")
        figure.update_yaxes(autorange="reversed", title=None)
        status = f"{title} · {len(rows)} 条 · 行业筛选 {industry or '全部'} · 趋势评分结合涨跌幅与成交额"
        return status, frame, figure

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

    def stock_disclosures(self, symbol, days=None, start="", end=""):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        data = DataSourceManager()
        policy = economics_config()["stock_news"]
        days = int(days or policy["default_days"])
        if days not in policy["day_choices"] or bool(start) != bool(end):
            raise ValueError("请选择日期范围，或同时填写开始与结束日期")
        timezone = ZoneInfo("Asia/Shanghai")
        today = datetime.now(timezone).date()
        last = date.fromisoformat(end) if end else today
        first = date.fromisoformat(start) if start else today - timedelta(days=days - 1)
        if first > last or last > today:
            raise ValueError("新闻日期必须按顺序且不能晚于今天")
        if hasattr(data, "stock_news_items"):
            rows = data.stock_news_items(code)
            try:
                reports = data.reports(symbol=code)[:3]
            except BusinessError:
                reports = []
        else:
            detail = data.stock_detail(code)
            rows, reports = detail.get("news") or [], detail.get("reports") or []
        filtered = []
        for item in rows:
            stamp = source_time(item.get("published_at"))
            if stamp and first <= stamp.astimezone(timezone).date() <= last:
                filtered.append((stamp, item))
        rows = [item for _, item in sorted(filtered, key=lambda entry: entry[0], reverse=True)]
        status = f"**{escape(code)}** · {first} – {last} · {len(rows)} 条资讯 / {len(reports)} 份近期研报"
        if not rows:
            status += " · 来源在所选时段未返回带日期的新闻"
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

    def stock_relationship_preview(self, symbol):
        code = resolve_stock_symbol(symbol, "股票代码/名称")
        store = GraphStore("rule_graph_runs")
        mode = DataSourceManager().mode
        for run in store.history():
            request = run["request"]
            if (
                run["status"] not in {"completed", "partial"}
                or request.get("data_mode") != mode
                or not matches_security(request, code, current_market())
            ):
                continue
            graph = store.result(run["run_id"])
            from .rule_graph_view import relationship_preview

            return relationship_preview(graph, request.get("date"), run["status"])
        return "该标的暂无已保存的规则证据。运行一次规则查询后即可快速查看。", [], None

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
        from .financial_views import financial_disclosures

        return financial_disclosures(EconomicAnalysis().fundamentals(code))
