"""Single-security research tabs and page-owned graph construction."""

from html import escape
from typing import Any
from urllib.parse import urlsplit

import gradio as gr
import pandas as pd

from src.core.config import get_settings
from src.core.diagnostics_config import diagnostics_config
from src.core.page_work import CURRENT_PAGE
from src.data import current_market
from src.engine.economics.config import economics_config
from src.engine.market.model_graph.config import config as model_graph_config
from src.frontend.service.graph_progress import READY, RULE_IDLE, RUNNING, graph_status
from src.frontend.service.rule_graph_view import rule_graph_view

from ..common.callbacks import safe as _safe
from ..common.components import plot as _plot
from ..common.components import table as _table
from ..common.data_sources import source_footer, table_sources
from ..handlers import DomainHandler
from ..service.foundation import RELATION_TYPE_CHOICES
from .economics import render_economics
from .model_relation_graph import render_model_graph_panel
from .research_layout import research_panel, research_panels, research_tabs


def render_stock_analysis(service: DomainHandler, default_relation_types: list[str], stock_symbol: gr.Textbox) -> None:
    search_url = escape(get_settings().api_prefix + "/securities/search", quote=True)
    gr.HTML(
        f'<div id="stock-suggestions" data-url="{search_url}" role="listbox" aria-label="证券候选" hidden></div>'
        '<p id="stock-search-status" role="status"></p>',
        elem_id="stock-suggestions-block",
    )
    with gr.Column(elem_id="stock-analysis-security"):
        security_title = gr.Markdown(elem_id="stock-security-resolved")
        gr.HTML(
            '<p id="stock-security-initial" role="status"></p>'
            '<div id="stock-security-pending">'
            '<span role="status" id="stock-security-pending-message"></span> '
            '<button type="button" id="stock-security-retry" hidden>重试切换标的</button></div>'
        )
    revision = gr.Textbox(elem_id="stock-security-revision", elem_classes=["route-control"])
    reset = gr.Button(elem_id="stock-security-reset", elem_classes=["route-control"])
    acknowledged = gr.HTML(elem_id="stock-security-ack", elem_classes=["route-control"])
    model_scope = gr.State("")
    with gr.Accordion("五档盘口", open=False):
        book_load = gr.Button("刷新盘口", elem_id="stock-order-book-load", scale=0)
        book_status = gr.Markdown(elem_id="stock-order-book-status")
        order_book = _table("五档盘口", 300, elem_id="stock-order-book", compact=True)
        book_load.click(_safe(service.stock_order_book, cancel_outputs=2), stock_symbol, [book_status, order_book])

    def load_profile(symbol):
        values = service.stock_profile(symbol)
        details = dict(zip(values["指标"], values["数值"], strict=True))
        code = details["证券代码"]
        overview = []
        for field in ("公司简介", "业务描述", "经营范围"):
            if text := details.get(field):
                overview.append(f"<h3>{field}</h3><p>{escape(str(text))}</p>")
        source = str(details.get("公司资料来源") or "")
        if source and urlsplit(source).scheme == "https":
            overview.append(
                f'<a href="{escape(source, quote=True)}" target="_blank" rel="noopener noreferrer">公司资料原文</a>'
            )
        rows = values.loc[~values["指标"].isin(["公司简介", "业务描述", "经营范围", "公司资料来源"])]
        return (
            rows,
            escape(f"{details['公司名称'] or code} · {code} · {details['市场']}"),
            "".join(overview),
            source_footer(details.get("来源"), source),
        )

    def rule_jobs():
        from src.engine.market.rule_graph_jobs import RuleGraphJobs

        return RuleGraphJobs()

    def enqueue_rules(symbol, depth, types):
        row = rule_jobs().start(symbol, depth, types)
        return row["run_id"], graph_status(row), *graph_initial_values, "", gr.update(active=True)

    def poll_rules(key, mode):
        page = CURRENT_PAGE.get()
        if (
            not key
            or mode != "rules"
            or page
            and page.view_label
            and page.view_label not in {("market", "stock/relationships"), ("market", "relations")}
        ):
            return gr.skip(), gr.skip(), gr.update(active=False)
        row = rule_jobs().detail(key)
        return (
            graph_status(row, rendering=row["status"] in READY, stopping=rule_jobs().store.cancelled(key)),
            key if row["status"] in READY else gr.skip(),
            gr.update(active=row["status"] in RUNNING),
        )

    def render_rules(ready, key, mode):
        if not ready or ready != key or mode != "rules":
            return tuple(gr.skip() for _ in range(7))
        jobs = rule_jobs()
        values = rule_graph_view(jobs.store.result(key))
        return (*values, graph_status(jobs.detail(key)))

    def cancel_rules(key):
        if not key:
            return gr.skip()
        row = rule_jobs().store.cancel(key)
        return graph_status(row, stopping=row["status"] in RUNNING)

    research_tabs("stock")
    with research_panels("stock"):
        with research_panel("fundamentals"):
            read_profile = gr.Button("读取上市公司概况", variant="primary", elem_id="stock-profile-load")
            introduction = gr.HTML(elem_id="stock-company-introduction")
            profile = _table("上市公司概况", 340)
            profile_sources = gr.HTML(source_footer())
            read_profile.click(
                _safe(load_profile, cancel_outputs=4),
                inputs=stock_symbol,
                outputs=[profile, security_title, introduction, profile_sources],
            )
        with research_panel("technical"):
            stock_period = gr.Dropdown(["daily", "weekly", "monthly"], value="daily", label="K 线周期")
            stock_count = gr.Slider(20, 240, value=80, step=20, label="K 线数量")
            stock_query = gr.Button(
                "分析技术指标",
                variant="primary",
                scale=0,
                min_width=120,
                elem_classes=["page-refresh-btn"],
                elem_id="stock-technical-load",
            )
            stock_summary = gr.Markdown(elem_classes=["status-strip"])
            stock_kline = _plot(
                label="K 线",
                elem_id="stock-kline-chart",
                elem_classes=["chart-panel", "no-i18n"],
            )
            with gr.Row():
                stock_score = _plot(
                    label="综合评分",
                    elem_classes=["chart-panel"],
                )
                stock_finance = _table(
                    "技术指标解读",
                    320,
                    elem_id="stock-indicator-readings",
                    value=pd.DataFrame([{"指标": "分析技术指标", "数值": None, "解读": "查询后显示技术指标解读。"}]),
                )
            with gr.Accordion("自选管理", open=False):
                stock_watch_group = gr.Number(label="自选分组 ID", precision=0)
                stock_add_watch = gr.Button("加入自选")
                stock_watch_status = gr.Markdown(elem_classes=["status-strip"])
                stock_watchlist = _table("自选行情", 260)
            stock_add_watch.click(
                _safe(service.add_stock_to_watchlist),
                inputs=[stock_symbol, stock_watch_group],
                outputs=[stock_watch_status, stock_watchlist],
            )
            with gr.Accordion("涨跌榜、龙头榜与趋势榜", open=False):
                with gr.Row():
                    trend_board = gr.Dropdown(
                        [("涨幅榜", "gainers"), ("跌幅榜", "decliners"), ("龙头榜", "leaders"), ("趋势榜", "trend")],
                        value="gainers",
                        label="榜单类型",
                        elem_id="stock-trend-ranking",
                    )
                    trend_industry = gr.Textbox(
                        label="行业关键字", placeholder="留空显示全部行业", elem_id="stock-trend-industry"
                    )
                    trend_limit = gr.Slider(5, 60, value=20, step=5, label="展示数量")
                    trend_load = gr.Button("读取趋势榜", variant="primary", elem_id="stock-trend-load")
                trend_status = gr.Markdown(elem_id="stock-trend-status")
                trend_table = _table("个股趋势榜", 340, elem_id="stock-trend-table", compact=True)
                trend_plot = _plot(label="个股趋势榜", elem_id="stock-trend-plot")
                trend_load.click(
                    _safe(service.stock_trend_board, cancel_outputs=3),
                    inputs=[stock_symbol, trend_board, trend_industry, trend_limit],
                    outputs=[trend_status, trend_table, trend_plot],
                    queue=False,
                )
            technical_sources = gr.HTML(source_footer())
            stock_summary.change(
                lambda summary: source_footer(
                    summary.split("数据源", 1)[-1].strip().strip("`") if "数据源" in summary else ""
                ),
                stock_summary,
                technical_sources,
                queue=False,
            )

        with research_panel("financials"):
            financial_reset = render_economics(service, "fundamentals", shared_symbol=stock_symbol)
        with research_panel("disclosures"):
            news_policy = economics_config()["stock_news"]
            with gr.Row():
                news_days = gr.Dropdown(
                    [(f"近 {days} 天", days) for days in news_policy["day_choices"]],
                    value=news_policy["default_days"],
                    label="新闻时间范围",
                )
                news_start = gr.Textbox(label="自定义开始日期", placeholder="YYYY-MM-DD")
                news_end = gr.Textbox(label="自定义结束日期", placeholder="YYYY-MM-DD")
            stock_news_status = gr.Markdown("默认查询近 30 天。填写起止日期可查询指定时段。")
            stock_news_query = gr.Button("读取公司资讯", variant="primary", elem_id="stock-news-load")
            stock_news = _table("公司新闻", 300, compact=True)
            stock_reports = _table("相关研报", 300, compact=True)
            gr.Markdown("财报披露记录可在「财务分析」查看。")
            stock_news_query.click(
                _safe(service.stock_disclosures, cancel_outputs=3),
                inputs=[stock_symbol, news_days, news_start, news_end],
                outputs=[stock_news_status, stock_news, stock_reports],
            )
            news_sources = gr.HTML(source_footer())
            stock_news.change(table_sources, stock_news, news_sources, queue=False)
        with research_panel("relationships"):
            relation_mode = gr.Radio(
                [("快速证据", "quick"), *model_graph_config()["ui"]["modes"]],
                value="rules",
                label="Graph construction mode",
                elem_id="relation-graph-mode",
            )
            with gr.Group(visible=False) as quick_graph_panel:
                quick_query = gr.Button("查看直接关系", elem_id="quick-graph-start", variant="primary")
                quick_status = gr.Markdown("读取最近保存的规则证据。")
                quick_edges = _table("直接关系与依据", 280, compact=True, elem_id="quick-graph-edges")
                quick_plot = _plot(label="直接关系", elem_id="quick-graph-plot")
                quick_query.click(
                    _safe(service.stock_relationship_preview, cancel_outputs=3),
                    stock_symbol,
                    [quick_status, quick_edges, quick_plot],
                    queue=False,
                )
            with gr.Group(visible=True) as rule_graph_panel:
                with gr.Row():
                    relation_depth = gr.Slider(
                        1,
                        5,
                        value=diagnostics_config()["rules"]["default_depth"],
                        step=1,
                        label="关系深度（1-5层，越深越慢）",
                    )
                    relation_types = gr.CheckboxGroup(
                        choices=RELATION_TYPE_CHOICES,
                        value=default_relation_types,
                        label="关系类型",
                    )
                    relation_query = gr.Button(
                        "查询关系",
                        elem_id="rule-graph-start",
                        variant="primary",
                        scale=0,
                        min_width=120,
                        elem_classes=["page-refresh-btn"],
                    )
                    relation_export = gr.Button("导出图谱JSON")
                relation_summary = gr.HTML(RULE_IDLE, elem_classes=["status-strip"], elem_id="rule-graph-status")
                relation_details = gr.Markdown()
                relation_export_status = gr.Markdown(elem_classes=["status-strip"])
                relation_export_file = gr.Textbox(
                    label="图谱导出文件路径", interactive=False, elem_classes=["route-control"]
                )
                rule_run_id = gr.Textbox(label="Rule graph run ID", elem_id="rule-graph-run-id", interactive=False)
                rule_timer = gr.Timer(value=1, active=False)
                rule_ready = gr.Textbox(value="", interactive=False, elem_classes=["route-control"])
                rule_cancel = gr.Button("Cancel rule graph", elem_id="rule-graph-cancel")
                rule_download = gr.File(label="Saved rule graph export", elem_id="rule-graph-download")
                relation_plot = _plot(
                    label="关联网络",
                    elem_id="rule-graph-plot",
                    elem_classes=["chart-panel"],
                )
                relation_fit = gr.Button("适应全部 / 重新居中")
                relation_evidence_choice = gr.Dropdown([], label="选择关系查看证据", interactive=True)
                relation_evidence = gr.HTML("<p>请选择关系查看来源、新闻内容及匹配依据。</p>")
                relation_plot.change(
                    _safe(service.relation_evidence_options),
                    inputs=relation_plot,
                    outputs=relation_evidence_choice,
                    queue=False,
                )
                relation_evidence_choice.change(
                    _safe(service.relation_evidence_detail),
                    inputs=[relation_plot, relation_evidence_choice],
                    outputs=relation_evidence,
                    queue=False,
                )
                relation_fit.click(
                    _safe(service.relation_fit), inputs=relation_plot, outputs=relation_plot, queue=False
                )
                with gr.Accordion("节点、关系与层级明细", open=False):
                    relation_analysis = _table("图谱分析", 300)
                    relation_paths = _table("层级链路", 300)
                    with gr.Row():
                        relation_nodes = _table("节点预览", 400)
                        relation_edges = _table("关系预览", 400)
                graph_outputs = [
                    relation_details,
                    relation_analysis,
                    relation_paths,
                    relation_nodes,
                    relation_edges,
                    relation_plot,
                    relation_export_status,
                    relation_export_file,
                    rule_download,
                ]
                graph_initial_values: tuple[Any, ...] = ("", [], [], [], [], None, "", "", None)
                relation_query.click(
                    _safe(enqueue_rules, cancel_outputs=len(graph_outputs) + 4),
                    inputs=[stock_symbol, relation_depth, relation_types],
                    outputs=[
                        rule_run_id,
                        relation_summary,
                        *graph_outputs,
                        rule_ready,
                        rule_timer,
                    ],
                    queue=False,
                    show_progress="hidden",
                )
                relation_export.click(
                    _safe(
                        lambda key: (
                            rule_jobs().store.result(key) and "Saved graph exported",
                            str(rule_jobs().store.directory(key) / "graph.json"),
                            str(rule_jobs().store.directory(key) / "graph.json"),
                        )
                    ),
                    inputs=rule_run_id,
                    outputs=[relation_export_status, relation_export_file, rule_download],
                    queue=True,
                )
                rule_cancel.click(
                    _safe(cancel_rules),
                    inputs=rule_run_id,
                    outputs=relation_summary,
                    queue=False,
                )
                rule_timer.tick(
                    _safe(poll_rules, cancel_outputs=3),
                    inputs=[rule_run_id, relation_mode],
                    outputs=[relation_summary, rule_ready, rule_timer],
                    queue=False,
                    show_progress="hidden",
                )
                rule_ready.change(
                    _safe(render_rules, cancel_outputs=7),
                    inputs=[rule_ready, rule_run_id, relation_mode],
                    outputs=[*graph_outputs[:6], relation_summary],
                    queue=False,
                    show_progress="hidden",
                )
            with gr.Accordion("图谱历史与证据", open=False):
                saved_relations = gr.Button("查看该标的已保存的关系")
                saved_relation_rows = _table("最近保存的关系", 300, compact=True)
            saved_relations.click(_safe(service.stock_relationships), inputs=stock_symbol, outputs=saved_relation_rows)
            relation_mode.change(
                lambda mode: (gr.update(visible=mode == "rules"), gr.update(visible=mode == "quick")),
                inputs=relation_mode,
                outputs=[rule_graph_panel, quick_graph_panel],
                queue=False,
            )

            @gr.render(
                inputs=[relation_mode, model_scope], triggers=[relation_mode.change, model_scope.change], queue=False
            )
            def _render_selected_relation_mode(mode, _scope):
                if mode == "model":
                    render_model_graph_panel(stock_symbol)

            gr.HTML(source_footer("连线的来源与原文见各条关系的证据"))

        with research_panel("events-risk"):
            risk_query = gr.Button("计算风险指标", variant="primary", elem_id="stock-risk-load")
            stock_risk = _table("风险指标", 260, compact=True)
            risk_query.click(_safe(service.stock_risk), inputs=stock_symbol, outputs=stock_risk)
            risk_sources = gr.HTML(source_footer())
            stock_risk.change(
                lambda rows: (
                    source_footer(*rows["依据"].dropna().astype(str).unique()) if "依据" in rows else source_footer()
                ),
                stock_risk,
                risk_sources,
                queue=False,
            )
    stock_query.click(
        _safe(service.stock),
        inputs=[stock_symbol, stock_period, stock_count],
        outputs=[stock_summary, stock_score, stock_finance, stock_kline, stock_news, stock_reports],
        queue=False,
    )
    cleared = [
        (book_status, ""),
        (order_book, []),
        (stock_summary, ""),
        (stock_score, None),
        (stock_finance, []),
        (stock_kline, None),
        (stock_news_status, ""),
        (stock_news, []),
        (stock_reports, []),
        (profile, []),
        (profile_sources, source_footer()),
        (technical_sources, source_footer()),
        (news_sources, source_footer()),
        (risk_sources, source_footer()),
        (introduction, ""),
        (stock_watch_status, ""),
        (stock_watchlist, []),
        (saved_relation_rows, []),
        (stock_risk, []),
        (rule_run_id, ""),
        (quick_status, "读取最近保存的规则证据。"),
        (quick_edges, []),
        (quick_plot, None),
        (relation_summary, RULE_IDLE),
        (relation_details, ""),
        (rule_ready, ""),
        (rule_timer, gr.update(active=False)),
        (relation_analysis, []),
        (relation_paths, []),
        (relation_nodes, []),
        (relation_edges, []),
        (relation_plot, None),
        (relation_export_status, ""),
        (relation_export_file, ""),
        (rule_download, None),
        (relation_evidence_choice, gr.update(choices=[], value=None)),
        (relation_evidence, ""),
        *financial_reset,
    ]

    def reset_security(symbol, serial):
        market = current_market()
        code = str(symbol or "").strip()
        title = f"{code} · {market}" if code else ""
        marker = f'<span data-stock-revision="{escape(serial, quote=True)}"></span>'
        return (*(value for _, value in cleared), escape(title), marker, serial)

    reset.click(
        _safe(reset_security, cancel_outputs=len(cleared) + 3),
        inputs=[stock_symbol, revision],
        outputs=[*(component for component, _ in cleared), security_title, acknowledged, model_scope],
        js="""() => [document.querySelector("#fundamentals-symbol textarea").value,
                     document.querySelector("#stock-security-revision textarea").value]""",
        queue=False,
        show_progress="hidden",
    )
