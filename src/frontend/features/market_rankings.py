"""On-demand ranking and disclosure views."""

from datetime import datetime, timezone
from html import escape

import gradio as gr

from src.core.exceptions import BusinessError
from src.data import DataSourceManager, current_market
from src.data.market_rankings import ranking_policy, stock_rankings

from ..common.callbacks import safe
from ..common.data_sources import source_footer
from ..common.navigation import workspace_link

_QUOTES = {
    "change_pct": "涨跌幅 (%)",
    "price": "现价",
    "amount": "成交额",
    "turnover": "换手率 (%)",
    "amplitude": "振幅 (%)",
    "relative_volume": "量比",
}
_DISCLOSURES = {
    "exchange": "交易所",
    "reason": "上榜原因",
    "buy_amount": "买入金额",
    "sell_amount": "卖出金额",
    "net_amount": "净买入金额",
    "source_url": "交易所披露",
}


def _cell(row, key):
    value = row.get(key)
    if key == "source_url" and value:
        return f'<a href="{escape(value, quote=True)}" target="_blank" rel="noopener noreferrer">披露入口</a>'
    if type(value) in (int, float):
        sign = "ranking-positive" if value > 0 else "ranking-negative" if value < 0 else ""
        color = sign if key in {"change_pct", "net_amount"} else ""
        return f'<span class="{color}">{value:,.2f}</span>'
    return escape(str(value)) if value else "—"


def _ranking_table(rows, market, kind):
    columns = _DISCLOSURES if kind == "disclosure" else _QUOTES
    if kind.startswith("limit_"):
        columns = {key: _QUOTES[key] for key in ("change_pct", "price", "amount", "turnover")} | {
            "industry": "所属行业"
        }
    headers = "".join(f'<th scope="col">{escape(label)}</th>' for label in columns.values())
    body = []
    for row in rows:
        link = workspace_link(
            f"{row['name']} {row['symbol']}", "market", "stock", market=market.lower(), symbol=row["symbol"]
        )
        cells = "".join(f"<td>{_cell(row, key)}</td>" for key in columns)
        body.append(f"<tr><th scope='row'>{link}</th>{cells}</tr>")
    return (
        '<div class="market-rankings-scroll"><table><thead><tr><th scope="col">股票</th>'
        + headers
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


def render_market_rankings():
    config = ranking_policy()
    with gr.Column(elem_id="market-stock-rankings"):
        gr.Markdown("### 个股榜单")
        with gr.Row():
            ranking = gr.Dropdown(
                [(item["label"], key) for key, item in config["rankings"].items()], value="gainers", label="榜单"
            )
            scope = gr.Dropdown(
                [("全市场", "all"), *((label, key) for key, label in config["boards"].items())],
                value="all",
                label="分类范围",
            )
            board = gr.Dropdown([], label="行业或概念板块", visible=False)
            disclosure_date = gr.Textbox(label="披露日期", placeholder="YYYY-MM-DD", visible=False)
            exchange = gr.Dropdown(
                [("全部交易所", "all"), ("上交所", "SH"), ("深交所", "SZ"), ("北交所", "BJ")],
                value="all",
                label="交易所",
                visible=False,
            )
            query = gr.Button("查询榜单", variant="primary", scale=0)
        status = gr.Markdown()
        table = gr.HTML()
        source = gr.HTML(source_footer())

        def load_boards(value):
            if value == "all":
                return gr.update(choices=[], value=None, visible=False), ""
            if current_market() != "CN":
                return gr.update(choices=[], value=None, visible=False), "当前市场暂无已验证的板块成分覆盖。"
            try:
                rows = DataSourceManager().sectors(board=value, limit=100)
            except (BusinessError, OSError, RuntimeError, ValueError):
                return gr.update(choices=[], value=None, visible=True), "板块列表暂不可用。"
            options = [(row["name"], row["code"]) for row in rows if str(row.get("code", "")).startswith("BK")]
            return gr.update(choices=options, value=None, visible=True), "请选择板块。" if options else "暂无适用板块。"

        def show(kind, range_key, board_code, stamp, venue):
            market = current_market()
            if range_key != "all" and not board_code:
                return "请选择行业或概念板块。", "", source_footer()
            if DataSourceManager().mode == "mock":
                return "实时报价榜单需要真实数据模式。", "", source_footer()
            try:
                data = stock_rankings(market, kind, board_code if range_key != "all" else "", (stamp or "").strip())
            except (BusinessError, OSError, RuntimeError, ValueError):
                return "榜单来源暂不可用，请稍后重试。", "", source_footer()
            if data["status"] == "unsupported":
                return "该榜单目前提供 A 股数据。", "", source_footer()
            rows = data["rows"]
            if kind == "disclosure" and venue != "all":
                rows = [row for row in rows if row["exchange"] == venue]
            date_label = data.get("date") or ""
            stamps = [value for row in rows if isinstance(value := row.get("timestamp"), (int, float)) and value > 0]
            if stamps:
                date_label = datetime.fromtimestamp(max(stamps), timezone.utc).isoformat(timespec="minutes")
            note = f"{market} · {len(rows)} 条" if rows else f"{market} · 当前筛选暂无数据"
            if data.get("universe"):
                note += f" · 来源覆盖 {data['universe']} 只"
            if data.get("partial"):
                note += " · 部分覆盖"
            note += f" · 金额单位 { {'CN': 'CNY', 'HK': 'HKD', 'US': 'USD'}[market] }"
            return note, _ranking_table(rows, market, kind) if rows else "", source_footer(data["source"], date_label)

        scope.change(safe(load_boards, cancel_outputs=2), scope, [board, status], show_progress="hidden")
        ranking.change(
            lambda kind: (
                gr.update(visible=kind in {"disclosure", "limit_up", "limit_down"}),
                gr.update(visible=kind == "disclosure"),
            ),
            ranking,
            [disclosure_date, exchange],
            queue=False,
        )
        query.click(
            safe(show, cancel_outputs=3), [ranking, scope, board, disclosure_date, exchange], [status, table, source]
        )
