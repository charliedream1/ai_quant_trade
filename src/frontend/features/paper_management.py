"""Select an account and manage its market, pool, strategy, and monitoring."""

import json

import gradio as gr
import pandas as pd

from src.core.repository import json_loads
from src.engine.market.resource_pool import ResourcePoolService
from src.engine.paper.monitoring import PaperMonitoring, policy
from src.frontend.common.callbacks import safe
from src.frontend.common.components import table
from src.frontend.common.navigation import workspace_link
from src.scheduler.executor import SchedulerService


def account_choices(include_portfolio=True):
    return [
        (f"{name} · {market or '—'} · #{identifier}", f"{kind}:{identifier}")
        for kind, identifier, name, market in PaperMonitoring().accounts()
        if include_portfolio or kind == "paper"
    ]


def _identity(value):
    kind, _, identifier = str(value or "").partition(":")
    if kind not in {"paper", "portfolio"} or not identifier.isdigit():
        raise gr.Error("请选择模拟账户")
    return kind, int(identifier)


def _pools(market, value=None):
    items = ResourcePoolService().list_pools(market)
    choices = [(f"{row['name']} · {row['symbol_count']}", row["id"]) for row in items if row["symbol_count"]]
    return gr.update(choices=choices, value=value if value in dict(choices).values() else None)


def _strategies():
    return [
        (f"{row['name']} · {row['version']}", row["id"])
        for row in PaperMonitoring().repo.list("strategies", order_by="id DESC")
    ]


def _history(job_id):
    if not job_id:
        return pd.DataFrame()
    rows = PaperMonitoring().repo.list(
        "job_executions",
        "job_id=?",
        (job_id,),
        order_by="id DESC",
        limit=policy()["history_limit"],
    )
    return pd.DataFrame(
        [{key: row[key] for key in ("triggered_at", "trigger_type", "status", "result_summary")} for row in rows]
    )


def render_paper_monitoring(manual_id, refresh, tab):
    with gr.Row():
        selection = gr.Dropdown([], label="选择模拟账户", elem_id="paper-account-selector")
        refresh_list = gr.Button("刷新账户列表", elem_id="paper-account-list-refresh")
    route = gr.Textbox(elem_id="route-paper-selection", elem_classes=["route-control"])
    portfolio_link = gr.HTML(workspace_link("在图形策略工坊创建组合模拟账户", "strategy", "workshop"))
    with gr.Accordion("配置与监控", open=True):
        with gr.Row():
            market = gr.Dropdown(
                [("A 股", "CN"), ("港股", "HK"), ("美股", "US")],
                value="CN",
                label="账户市场",
                interactive=False,
            )
            pool = gr.Dropdown([], label="资源池", elem_id="paper-monitor-pool")
            strategy = gr.Dropdown([], label="关联策略", elem_id="paper-monitor-strategy")
            interval = gr.Dropdown(
                [(f"{value} 分钟", value) for value in policy()["interval_minutes"]],
                value=policy()["default_minutes"],
                label="监控频率",
                elem_id="paper-monitor-interval",
            )
        with gr.Row():
            enabled = gr.Checkbox(label="启用定时监控", elem_id="paper-monitor-enabled")
            automated = gr.Checkbox(label="允许策略提交模拟委托", elem_id="paper-monitor-automated")
        parameters = gr.Code(label="策略参数", language="json", value="{}", lines=3)
        with gr.Row():
            save = gr.Button("保存监控配置", variant="primary", elem_id="paper-monitor-save")
            run = gr.Button("执行一次监控", elem_id="paper-monitor-run")
        status = gr.Markdown("选择账户后可查看和保存监控配置。", elem_id="paper-monitor-status")
        history = table("监控记录", 210, elem_id="paper-monitor-history")
    portfolio = gr.JSON(label="组合模拟账本", visible=False)

    def list_accounts(identifier=None):
        choices = account_choices()
        candidate = f"paper:{int(identifier)}" if identifier else None
        value = candidate if candidate in dict(choices).values() else (choices[0][1] if choices else None)
        return gr.update(choices=choices, value=value)

    def load(key):
        kind, identifier = _identity(key)
        monitoring = PaperMonitoring()
        row = monitoring.settings(kind, identifier)
        summary = f"最近运行 {row['last_run_at'] or '—'} · 下次监控 {row['next_run_at'] or '—'}"
        if row["strategy_id"]:
            summary += f" · 策略 #{row['strategy_id']} {row.get('strategy_version') or row.get('version_id') or ''}"
        account = monitoring.account(kind, identifier)
        if not row["pool_id"] and row["universe_symbols"]:
            summary += f" · 回测继承标的 {len(row['universe_symbols'])} 只"
        return (
            gr.update(value=row["market"], interactive=kind == "portfolio" and not account.get("last_as_of")),
            _pools(row["market"], row["pool_id"]),
            gr.update(choices=_strategies(), value=row["strategy_id"], interactive=kind == "paper"),
            row["interval"],
            row["enabled"],
            row["automated"],
            gr.update(value=json.dumps(row["parameters"], ensure_ascii=False, indent=2), interactive=kind == "paper"),
            summary,
            _history(row["job_id"]),
            gr.update(value=account.get("state"), visible=kind == "portfolio"),
            identifier if kind == "paper" else None,
            gr.update(visible=kind == "portfolio"),
        )

    def save_config(key, market_code, pool_id, strategy_id, minutes, scheduled, execute, params):
        kind, identifier = _identity(key)
        parsed = json_loads(params or "{}", None)
        if not isinstance(parsed, dict):
            raise gr.Error("策略参数须为 JSON 对象")
        try:
            PaperMonitoring().save(
                kind,
                identifier,
                {
                    "market": market_code,
                    "pool_id": pool_id,
                    "strategy_id": strategy_id,
                    "interval": minutes,
                    "enabled": scheduled,
                    "automated": execute,
                    "parameters": parsed,
                },
            )
        except ValueError as exc:
            raise gr.Error(str(exc)) from None
        return load(key)

    def run_once(key):
        kind, identifier = _identity(key)
        stored = PaperMonitoring().settings(kind, identifier)
        if not stored["job_id"]:
            raise gr.Error("请先保存监控配置")
        detail = SchedulerService().trigger(stored["job_id"])
        refreshed = list(load(key))
        refreshed[7] = f"{detail.get('status', '')} · {detail.get('result_summary', '')}"
        return tuple(refreshed)

    outputs = [
        market,
        pool,
        strategy,
        interval,
        enabled,
        automated,
        parameters,
        status,
        history,
        portfolio,
        manual_id,
        portfolio_link,
    ]

    def load_selected(key):
        return load(key) if key else tuple(gr.skip() for _ in outputs)

    def refresh_choices(key, identifier):
        choices = account_choices()
        if key in dict(choices).values():
            return gr.update(choices=choices, value=key)
        return list_accounts(identifier)

    for event in (refresh_list.click, tab.select):
        event(safe(refresh_choices), [selection, manual_id], selection, queue=False).then(
            safe(load_selected, cancel_outputs=len(outputs)), selection, outputs, queue=False
        )
    selection.input(safe(load, cancel_outputs=len(outputs)), selection, outputs, queue=False)

    def select_from_manual(identifier, key):
        if not identifier or key == f"paper:{int(identifier)}":
            return gr.skip()
        return list_accounts(identifier)

    manual_id.change(select_from_manual, [manual_id, selection], selection, queue=False).then(
        safe(load_selected, cancel_outputs=len(outputs)),
        selection,
        outputs,
        queue=False,
    )

    def open_from_route(key):
        return gr.update(choices=account_choices(), value=key), *load(key)

    route.change(safe(open_from_route, cancel_outputs=len(outputs) + 1), route, [selection, *outputs], queue=False)
    market.input(_pools, market, pool, queue=False)
    save.click(
        safe(save_config, cancel_outputs=len(outputs)),
        [selection, market, pool, strategy, interval, enabled, automated, parameters],
        outputs,
        queue=False,
    )
    run.click(safe(run_once, cancel_outputs=len(outputs)), selection, outputs)
    refresh.click(safe(load, cancel_outputs=len(outputs)), selection, outputs, queue=False)
