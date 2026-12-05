"""Chart-first homepage composition; detailed data stays in an expandable section."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import gradio as gr

from src.core.repository import Repository
from src.data import current_market, normalize_market
from src.engine.market.news_topics import policy as keyword_policy
from src.engine.paper.monitoring import PaperMonitoring
from src.engine.paper.monitoring import policy as paper_policy

from ..common.callbacks import safe
from ..common.components import plot as _plot
from ..common.components import table
from ..common.data_sources import source_footer, table_sources
from ..common.navigation import workspace_link
from ..handlers import DomainHandler
from ..service.foundation import ACCOUNT_MODE_CHOICES, switch_ui_market
from ..service.home_tables import home_styled_frame
from ..service.home_views import release_calendar
from .paper_management import account_choices


def render_home(
    service: DomainHandler, market_switcher: gr.Radio, market_status: gr.Markdown, load_event: Callable[..., Any]
) -> None:
    selection = gr.State({"market": current_market(), "mode": "paper", "revision": 0})
    market_revision = gr.State(0)
    account_revision = gr.Textbox(value="", elem_classes=["route-control"])
    with gr.Column(elem_id="home-dashboard"):
        with gr.Row(elem_classes=["home-control-row"]):
            gr.HTML("<div class='home-title'><strong>账户与市场总览</strong></div>")
            account_mode = gr.Radio(
                ACCOUNT_MODE_CHOICES,
                value="paper",
                label="账户视角",
                scale=0,
                elem_id="home-account-mode",
            )
            refresh = gr.Button(
                "刷新总览",
                variant="primary",
                scale=0,
                min_width=105,
                elem_id="home-refresh",
                elem_classes=["page-refresh-btn"],
            )
        with gr.Row():
            paper_selection = gr.Dropdown([], label="模拟账户", elem_id="home-paper-account")
            paper_entry = gr.HTML(workspace_link("管理模拟账户", "simulation", "paper"), elem_id="home-paper-manage")
        paper_timer = gr.Timer(paper_policy()["dashboard_poll_seconds"])
        status = gr.Markdown("正在读取账户、行情与任务快照。", elem_id="home-data-status")
        alerts = gr.HTML(elem_id="home-alerts")
        kpis = gr.HTML(elem_id="home-kpis")
        with gr.Row(elem_classes=["home-primary-row"]):
            with gr.Column(scale=2, min_width=340):
                trend = _plot(label="账户净值", show_label=False, elem_id="home-trend", elem_classes=["home-chart"])
            with gr.Column(scale=1, min_width=270):
                allocation = _plot(
                    label="资金配置", show_label=False, elem_id="home-allocation", elem_classes=["home-chart"]
                )
        with gr.Row(elem_classes=["home-risk-row"]):
            with gr.Column(scale=2, min_width=340):
                risk = gr.HTML(elem_id="home-risk")
                risk_alerts = gr.HTML(elem_id="home-risk-alerts")
            risk_radar = _plot(
                label="风险雷达", show_label=False, elem_id="home-risk-radar", elem_classes=["home-chart"]
            )
        market_brief = gr.HTML(elem_id="home-market-summary")
        releases = gr.HTML(elem_id="home-release-calendar")
        with gr.Row(elem_classes=["home-secondary-row"]):
            sentiment = _plot(
                label="市场情绪雷达", show_label=False, elem_id="home-sentiment", elem_classes=["home-chart"]
            )
            sectors = _plot(label="板块涨跌概览", show_label=False, elem_id="home-sectors", elem_classes=["home-chart"])
            contribution = _plot(
                label="持仓浮动盈亏", show_label=False, elem_id="home-contribution", elem_classes=["home-chart"]
            )
        keyword_mode = gr.Radio(
            keyword_policy()["modes"]["choices"], value="lexical", label="关键词提取", elem_id="home-keyword-mode"
        )
        themes = gr.HTML(elem_id="home-themes")
        with gr.Row(elem_classes=["home-actions-row"]):
            with gr.Column(scale=2, min_width=310):
                gr.HTML("<div class='home-section-title'><strong>待处理事项</strong><span>按优先级排列</span></div>")
                actions_summary = gr.HTML(elem_id="home-actions")
            with gr.Column(scale=1, min_width=250):
                gr.HTML(
                    "<div class='home-section-title'><strong>执行状态</strong><span>回测、运行与定时任务</span></div>"
                )
                operations = gr.HTML(elem_id="dashboard-ai-workbench-entry")
        news = gr.HTML(elem_id="home-news")
        with gr.Accordion("完整数据与历史明细", open=False, elem_id="home-details") as details:
            gr.Markdown("数值色阶：红为正、绿为负，零值中性；蓝色表示规模，状态色另附文字。")
            holdings = table("持仓股票与行情", elem_classes=["home-semantic-table"])
            indices = table("主要指数", elem_classes=["home-semantic-table"])
            watchlist = table("自选行情", elem_classes=["home-semantic-table"])
            with gr.Row():
                monitor = table("短线监控雷达", elem_classes=["home-semantic-table"])
                style = table("市场风格", elem_classes=["home-semantic-table"])
            with gr.Row():
                theme = table("题材主动链", elem_classes=["home-semantic-table"])
                paths = table("下一交易段路径", elem_classes=["home-semantic-table"])
            risk_table = table("账户分层与风险", elem_classes=["home-semantic-table"])
            trade_history = table("历史交易与订单", elem_classes=["home-semantic-table"])
            with gr.Row():
                actions = table("待处理事项明细", elem_classes=["home-semantic-table"])
                strategy = table("策略与任务状态", elem_classes=["home-semantic-table"])

        sources = gr.HTML(source_footer())
        indices.change(table_sources, indices, sources, queue=False)

    def bind(event: Callable[..., Any], force: bool, *, account_only: bool = False) -> None:
        def keep(state, revision):
            return state["revision"] == revision

        def account(mode, state, selected):
            revision = state["revision"]
            result = service.home_account(mode, force_refresh=force, selection=selected or "")
            return result if keep(state, revision) else tuple(gr.skip() for _ in range(9))

        def operations_load(mode, state, selected):
            revision = state["revision"]
            result = service.home_operations(mode, force_refresh=force, selection=selected or "")
            return result if keep(state, revision) else tuple(gr.skip() for _ in range(3))

        def market_load(mode, state):
            revision = state["revision"]
            result = service.home_market_snapshot(mode, force_refresh=force)
            return result if keep(state, revision) else tuple(gr.skip() for _ in range(5))

        def news_load(mode, keywords, state):
            revision = state["revision"]
            result = service.home_news_bundle(mode, keywords, force_refresh=force)
            return result if keep(state, revision) else (gr.skip(), gr.skip())

        account_read = event(
            safe(account),
            inputs=[account_mode, selection, paper_selection],
            outputs=[status, kpis, risk, risk_alerts, risk_radar, trend, allocation, contribution, holdings],
            queue=False,
        )
        if account_only:
            account_read.then(
                safe(operations_load),
                inputs=[account_mode, selection, paper_selection],
                outputs=[alerts, actions_summary, operations],
                queue=False,
            )
            return
        event(
            safe(operations_load),
            inputs=[account_mode, selection, paper_selection],
            outputs=[alerts, actions_summary, operations],
            queue=False,
        )
        event(
            safe(market_load),
            inputs=[account_mode, selection],
            outputs=[market_brief, sentiment, sectors, indices, watchlist],
            queue=False,
        )
        event(safe(news_load), inputs=[account_mode, keyword_mode, selection], outputs=[news, themes], queue=False)

    def market_changed(value: str, state):
        market = normalize_market(value)
        changed = market != state["market"]
        if not changed:
            return f"Market: {market}", gr.skip(), gr.skip()
        state.update(market=market, revision=state["revision"] + 1)
        switch_ui_market(value)
        return f"Market: {market}", state, state["revision"]

    market_switcher.input(
        safe(market_changed, cancel_outputs=3),
        inputs=[market_switcher, selection],
        outputs=[market_status, selection, market_revision],
        queue=False,
    )
    bind(market_revision.change, True)
    bind(refresh.click, True)

    def account_changed(mode, state):
        changed = mode != state["mode"]
        state.update(mode=mode, revision=state["revision"] + int(changed))
        return state

    account_event = account_mode.input(
        account_changed, inputs=[account_mode, selection], outputs=selection, queue=False
    )
    bind(account_event.then, False, account_only=True)
    bind(load_event, False)
    bind(paper_selection.change, True, account_only=True)
    bind(account_revision.change, True, account_only=True)

    def account_options(value):
        choices = account_choices()
        valid = {key for _, key in choices}
        if value not in valid:
            previous = Repository().db.query_one(
                "SELECT id FROM paper_accounts ORDER BY updated_at DESC,id DESC LIMIT 1"
            )
            value = f"paper:{previous['id']}" if previous else choices[0][1] if choices else None
        return gr.update(choices=choices, value=value)

    load_event(safe(account_options), inputs=paper_selection, outputs=paper_selection, queue=False)
    refresh.click(safe(account_options), inputs=paper_selection, outputs=paper_selection, queue=False)

    def paper_link(key, mode):
        if mode != "paper":
            return gr.update(visible=False)
        suffix = ""
        if key:
            kind, identifier = key.split(":")
            row = PaperMonitoring().settings(kind, int(identifier))
            suffix = " · 监控启用" if row["enabled"] else " · 监控暂停"
        return gr.update(
            value=workspace_link("管理模拟账户" + suffix, "simulation", "paper", paper_selection=key),
            visible=True,
        )

    for change in (paper_selection.change, account_mode.input, account_revision.change):
        change(safe(paper_link), inputs=[paper_selection, account_mode], outputs=paper_entry, queue=False)
    account_mode.input(lambda mode: gr.update(visible=mode == "paper"), account_mode, paper_selection, queue=False)

    def revision_if_changed(mode, key, prior):
        if mode != "paper" or not key:
            return gr.skip()
        kind, identifier = key.split(":")
        repo = Repository()
        if kind == "paper":
            stamp = repo.db.query_one(
                "SELECT p.updated_at, MAX(n.created_at) AS valuation, MAX(j.updated_at) AS schedule "
                "FROM paper_accounts p LEFT JOIN paper_nav_history n ON n.account_id=p.id "
                "LEFT JOIN paper_account_settings s ON s.account_kind='paper' AND s.account_id=p.id "
                "LEFT JOIN scheduled_jobs j ON j.id=s.job_id WHERE p.id=? GROUP BY p.id",
                (int(identifier),),
            )
        else:
            stamp = repo.db.query_one(
                "SELECT p.updated_at, p.version, s.updated_at AS settings "
                "FROM strategy_pipeline_accounts p LEFT JOIN paper_account_settings s "
                "ON s.account_kind='portfolio' AND s.account_id=p.id WHERE p.id=?",
                (int(identifier),),
            )
        value = str((key, stamp))
        return value if prior and value != prior else gr.skip()

    def initialize_revision(mode, key):
        return revision_if_changed(mode, key, "initial")

    paper_selection.change(
        safe(initialize_revision),
        inputs=[account_mode, paper_selection],
        outputs=account_revision,
        queue=False,
    )
    paper_timer.tick(
        safe(revision_if_changed),
        inputs=[account_mode, paper_selection, account_revision],
        outputs=account_revision,
        queue=False,
    )
    load_event(release_calendar, outputs=releases, queue=False)
    refresh.click(release_calendar, outputs=releases, queue=False)
    keyword_mode.input(
        safe(lambda mode: service.home_themes(keyword_mode=mode)),
        inputs=keyword_mode,
        outputs=themes,
        trigger_mode="always_last",
    )

    def market_details(mode: str) -> tuple:
        return tuple(home_styled_frame(frame) for frame in service.dashboard_market(mode)[:4])

    details.expand(safe(market_details), inputs=account_mode, outputs=[monitor, style, theme, paths], queue=False)
    details.expand(
        safe(lambda mode: home_styled_frame(service.dashboard_account(mode)[0])),
        inputs=account_mode,
        outputs=risk_table,
        queue=False,
    )
    details.expand(safe(service.dashboard_trade_history), inputs=account_mode, outputs=trade_history, queue=False)
    details.expand(
        safe(lambda mode: tuple(home_styled_frame(frame) for frame in service.dashboard_strategy(mode))),
        inputs=account_mode,
        outputs=[actions, strategy],
        queue=False,
    )
