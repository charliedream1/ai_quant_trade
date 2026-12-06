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
from src.strategy.strategy_store import StrategyStore

CADENCE_LABELS = {
    "daily": "日线，每个交易日触发一次",
    "quote": "盘中按报价检查",
    "close": "盘后按日线执行",
    "manual": "手动执行",
}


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
    choices = [(f"{row['name']} · {row['symbol_count']}", row["id"]) for row in items]
    return gr.update(choices=choices, value=value if value in dict(choices).values() else None)


def _strategies():
    return [
        (f"{row['name']} · {row['version']} · {row['status']}", row["id"])
        for row in PaperMonitoring().repo.list("strategies", order_by="id DESC")
    ]


def _strategy_description(strategy_id):
    if not strategy_id:
        return "未关联策略。账户可手动委托或定时检查挂单。", "quote"
    store = StrategyStore()
    row = store.get(int(strategy_id))
    schema = row.get("default_params")
    if isinstance(schema, dict) and schema.get("pipeline_version"):
        cadence = "close"
    else:
        capabilities = set(store.validator.validate_source(row["code"])["capabilities"])
        cadence = "daily" if "bar" in capabilities else "quote" if "tick" in capabilities else "manual"
    text = str(row.get("description") or row.get("interface_type") or row["name"])
    return text, cadence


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


def render_paper_monitoring(manual_id, refresh, form_scope):
    with gr.Row():
        selection = gr.Dropdown(
            account_choices(), label="选择模拟账户", elem_id="paper-account-selector", interactive=True
        )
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
            pool = gr.Dropdown([], label="资源池", elem_id="paper-monitor-pool", interactive=True)
            strategy = gr.Dropdown([], label="关联策略", elem_id="paper-monitor-strategy", interactive=True)
            interval = gr.Dropdown(
                [(f"{value} 分钟", value) for value in policy()["interval_minutes"]],
                value=policy()["default_minutes"],
                label="监控频率",
                elem_id="paper-monitor-interval",
            )
        with gr.Row():
            refresh_pools = gr.Button("刷新资源池", scale=0)
            gr.HTML(workspace_link("管理共享资源池", "market", "watchlist", tab="resources"))
            gr.HTML(workspace_link("打开策略库", "strategy", "management"))
        description = gr.Textbox(label="策略说明", interactive=False, lines=2)
        cadence_label = gr.Textbox(label="策略触发方式", interactive=False)
        with gr.Accordion("从内置示例添加策略", open=False):
            examples = gr.Dropdown([], label="内置策略示例", interactive=True)
            show_examples = gr.Button("加载内置策略示例")
            example_description = gr.Textbox(label="示例说明", interactive=False)
            add_example = gr.Button("添加为可用策略")
        with gr.Row():
            enabled = gr.Checkbox(label="启用定时监控", elem_id="paper-monitor-enabled")
            automated = gr.Checkbox(label="允许策略提交模拟委托", elem_id="paper-monitor-automated")
        parameters = gr.Code(label="策略参数", language="json", value="{}", lines=3)
        with gr.Accordion("模拟成交参数", open=False):
            with gr.Row():
                buy_fee = gr.Number(label="买入佣金（%）")
                sell_fee = gr.Number(label="卖出佣金（%）")
                minimum_fee = gr.Number(label="最低佣金（账户币种）")
                slip = gr.Number(label="滑点（%）")
            cost_note = gr.Markdown()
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
        info, cadence = _strategy_description(row["strategy_id"])
        if kind == "portfolio":
            cadence = "close"
        costs = json_loads(account.get("execution_costs"), {})
        if not costs and kind == "paper":
            from src.engine.paper.execution import account_costs

            costs = account_costs(row["market"])
        if not row["pool_id"] and row["universe_symbols"]:
            summary += f" · 回测继承标的 {len(row['universe_symbols'])} 只"
        return (
            gr.update(value=row["market"], interactive=bool(monitoring.market_editable(kind, account))),
            _pools(row["market"], row["pool_id"]),
            gr.update(choices=_strategies(), value=row["strategy_id"], interactive=kind == "paper"),
            gr.update(value=row["interval"], visible=cadence == "quote"),
            row["enabled"],
            row["automated"],
            gr.update(value=json.dumps(row["parameters"], ensure_ascii=False, indent=2), interactive=kind == "paper"),
            summary,
            _history(row["job_id"]),
            gr.update(value=account.get("state"), visible=kind == "portfolio"),
            identifier if kind == "paper" else None,
            gr.update(visible=kind == "portfolio"),
            info,
            CADENCE_LABELS[cadence],
            gr.update(value=costs.get("buy_commission_rate", 0) * 100, interactive=kind == "paper"),
            gr.update(value=costs.get("sell_commission_rate", 0) * 100, interactive=kind == "paper"),
            gr.update(value=costs.get("minimum_commission", 0), interactive=kind == "paper"),
            gr.update(value=costs.get("slippage_rate", 0) * 100, interactive=kind == "paper"),
            "组合账户使用已发布策略的执行配置。" if kind == "portfolio" else "保存后用于后续成交。历史成交保留原费用。",
            f"{identifier}:{row['market']}" if kind == "paper" else "",
        )

    def save_config(
        key, market_code, pool_id, strategy_id, minutes, scheduled, execute, params, buy, sell, minimum, rate
    ):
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
                    **(
                        {"execution_costs": _cost_values(kind, identifier, market_code, buy, sell, minimum, rate)}
                        if kind == "paper"
                        else {}
                    ),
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
        description,
        cadence_label,
        buy_fee,
        sell_fee,
        minimum_fee,
        slip,
        cost_note,
        form_scope,
    ]

    def load_selected(key):
        return load(key) if key else tuple(gr.skip() for _ in outputs)

    def refresh_choices(key, identifier):
        choices = account_choices()
        if key in dict(choices).values():
            return gr.update(choices=choices, value=key)
        return list_accounts(identifier)

    refresh_list.click(safe(refresh_choices), [selection, manual_id], selection, queue=False).then(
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

    def market_inputs(code):
        from src.engine.paper.execution import account_costs

        costs = account_costs(code)
        return (
            _pools(code),
            costs["buy_commission_rate"] * 100,
            costs["sell_commission_rate"] * 100,
            costs["minimum_commission"],
            costs["slippage_rate"] * 100,
        )

    def select_strategy(strategy_id):
        info, timing = _strategy_description(strategy_id)
        return info, CADENCE_LABELS[timing], gr.update(visible=timing == "quote"), "{}"

    def example_choices():
        store = StrategyStore()
        return gr.update(choices=[(row["name"], row["path"]) for row in store.examples() if row["valid"]])

    def example_info(path):
        if not path:
            return ""
        data = StrategyStore().example_detail(path)
        return data["intro"].get("description") or data["intro"].get("title") or data["name"]

    def import_example(path):
        if not path:
            raise gr.Error("请选择内置示例")
        row = StrategyStore().import_example(path, {"status": "可用"})
        return gr.update(choices=_strategies(), value=row["id"]), *select_strategy(row["id"])

    market.input(
        safe(market_inputs, cancel_outputs=5), market, [pool, buy_fee, sell_fee, minimum_fee, slip], queue=False
    )
    refresh_pools.click(_pools, [market, pool], pool, queue=False)
    strategy.input(
        safe(select_strategy, cancel_outputs=4),
        strategy,
        [description, cadence_label, interval, parameters],
        queue=False,
    )
    show_examples.click(safe(example_choices), outputs=examples, queue=False)
    examples.input(safe(example_info), examples, example_description, queue=False)
    add_example.click(
        safe(import_example, cancel_outputs=5),
        examples,
        [strategy, description, cadence_label, interval, parameters],
        queue=False,
    )
    save.click(
        safe(save_config, cancel_outputs=len(outputs)),
        [
            selection,
            market,
            pool,
            strategy,
            interval,
            enabled,
            automated,
            parameters,
            buy_fee,
            sell_fee,
            minimum_fee,
            slip,
        ],
        outputs,
        queue=False,
    )
    run.click(safe(run_once, cancel_outputs=len(outputs)), selection, outputs)
    refresh.click(safe(load, cancel_outputs=len(outputs)), selection, outputs, queue=False)


def _cost_values(kind, identifier, market, buy, sell, minimum, rate):
    from src.engine.paper.execution import account_costs

    account = PaperMonitoring().account(kind, identifier)
    previous = json_loads(account.get("execution_costs"), {}) if account["market"] == market else {}
    before = previous or account_costs(market)
    overrides = {
        "buy_commission_rate": buy / 100,
        "sell_commission_rate": sell / 100,
        "minimum_commission": minimum,
        "slippage_rate": rate / 100,
    }
    if overrides["slippage_rate"] != before["slippage_rate"]:
        overrides["slippage_mode"] = "ratio"
    return overrides
