"""Guided Qlib experiments with progress and recorded metrics."""

import json
from pathlib import Path

import gradio as gr
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.core.config import get_settings
from src.core.task_control import cancel_lease
from src.engine.research.qlib_lab import (
    dataset_scope,
    lab_settings,
    launch_backtest,
    launch_rule_backtest,
    launch_training,
    model_catalog,
    register_dataset,
)
from src.engine.research.qlib_pool_selection import qlib_candidates, qlib_catalog, qlib_context, qlib_rank_history
from src.engine.research.qlib_workflow import QLIB_TASK, QlibWorkflowService

from ..common.callbacks import safe
from .backtest_pools import render_pool_picker


def render_qlib_lab():
    def choices(category, market=None):
        return [
            (row.get("label", key), key)
            for key, row in lab_settings()[category].items()
            if not market or row.get("region", "cn") == market
        ]

    gr.Markdown("训练生成样本外信号。回测可重复使用同一训练记录来对比组合策略。")
    with gr.Accordion("登记本地数据集", open=False):
        label = gr.Textbox(label="数据集名称")
        provider = gr.Textbox(label="Qlib 数据目录")
        market = gr.Textbox(label="股票池")
        index_symbol = gr.Textbox(label="数据集默认基准")
        region = gr.Dropdown(["cn", "us"], value="cn", label="市场区域")
        register = gr.Button("登记数据集")
    with gr.Tabs():
        with gr.Tab("训练模型"):
            with gr.Row():
                training_market = gr.Dropdown(
                    [("全部市场", ""), ("A 股", "cn"), ("美股", "us")], value="", label="实验市场", interactive=True
                )
                dataset = gr.Dropdown(choices("datasets"), label="Qlib 数据集", interactive=True)
                training_pool = gr.Dropdown([], label="实验股票池", interactive=False)
                model = gr.Dropdown([], label="模型", interactive=True)
                models_refresh = gr.Button(
                    "读取模型目录", scale=0, variant="secondary", elem_id="qlib-model-catalog-refresh"
                )
            model_availability = gr.Markdown()
            dataset_coverage = gr.Markdown("选择数据集后显示覆盖范围和建议划分。", elem_id="qlib-dataset-coverage")
            apply_dataset = gr.Button("应用数据集", scale=0)
            dates: list[gr.DateTime] = []
            for phase_name, phase in (("train", "训练"), ("validation", "验证"), ("test", "测试")):
                with gr.Row():
                    dates.extend(
                        gr.DateTime(
                            label=f"{phase}{label}",
                            include_time=False,
                            type="string",
                            elem_id=f"qlib-{phase_name}-{point}",
                        )
                        for point, label in (("start", "开始"), ("end", "结束"))
                    )
            train_selection = render_pool_picker(
                [dataset, training_pool, dates[0]],
                qlib_context,
                catalog=qlib_catalog,
                load=qlib_candidates,
                screen=qlib_rank_history,
                title="训练股票池",
                native=True,
            )
            train = gr.Button("开始训练", variant="primary")
            with gr.Accordion("统计策略直接回测", open=False):
                rule_profile = gr.Dropdown(
                    [
                        (row["label"], key)
                        for key, row in lab_settings()["signal_profiles"].items()
                        if row["kind"] == "rule"
                    ],
                    label="统计信号",
                    value="momentum",
                    interactive=True,
                )
                rule_strategy = gr.Dropdown(
                    choices("strategies"), label="统计组合策略", value="equal_weight", interactive=True
                )
                rule_benchmark = gr.Textbox(label="统计策略基准", placeholder="留空使用数据集基准")
                gr.Markdown("使用上方选择的数据集、股票池和测试日期。")
                rule_selection = render_pool_picker(
                    [dataset, training_pool, dates[4]],
                    qlib_context,
                    catalog=qlib_catalog,
                    load=qlib_candidates,
                    screen=qlib_rank_history,
                    native=True,
                    period_outputs=(dates[4], dates[5]),
                )
                rule_backtest = gr.Button("回测统计策略", variant="primary")
        with gr.Tab("信号回测"):
            with gr.Row():
                source_run = gr.Dropdown([], label="已完成训练", interactive=True)
                refresh_training = gr.Button("刷新已完成训练", scale=0)
            with gr.Row():
                strategy = gr.Dropdown(choices("strategies"), label="策略", interactive=True)
                benchmark = gr.Textbox(label="基准", placeholder="留空使用训练记录的基准")
            backtest_coverage = gr.Markdown("请选择已完成的训练记录。")
            with gr.Row():
                backtest_start = gr.DateTime(
                    label="回测开始", include_time=False, type="string", elem_id="qlib-backtest-start"
                )
                backtest_end = gr.DateTime(
                    label="回测结束", include_time=False, type="string", elem_id="qlib-backtest-end"
                )
            backtest_selection = render_pool_picker(
                [source_run, backtest_start, backtest_end],
                lambda run, first, last: qlib_context(before=first, training_id=run, last=last),
                catalog=qlib_catalog,
                load=qlib_candidates,
                screen=qlib_rank_history,
                native=True,
                period_outputs=(backtest_start, backtest_end),
            )
            backtest = gr.Button("运行回测", variant="primary")
    cfg = lab_settings()
    assumptions = cfg["execution"]
    fees = cfg["backtest"]["exchange_kwargs"]
    with gr.Accordion("Qlib 成交与费用", open=False):
        with gr.Row():
            open_fee = gr.Number(label="买入费率（基点）", value=fees["open_cost"] * 10_000)
            close_fee = gr.Number(label="卖出费率（基点）", value=fees["close_cost"] * 10_000)
            min_fee = gr.Number(label="每笔最低费用（账户币种）", value=fees["min_cost"])
        with gr.Row():
            slip = gr.Number(
                label="单边滑点（基点）",
                value=assumptions["slippage_bps"],
                info="敏感性测试 " + " / ".join(map(str, assumptions["stress_slippage_bps"])),
            )
            participation = gr.Number(
                label="历史均量参与上限（%）",
                value=assumptions["max_participation_pct"],
                info="填 0 关闭容量限制",
            )
            window = gr.Number(label="量能窗口（交易日）", value=assumptions["liquidity_window"])
            fill = gr.Dropdown(
                [("下一交易日开盘", "open"), ("下一交易日收盘", "close")], value=fees["deal_price"], label="成交时点"
            )
    execution_inputs = [open_fee, close_fee, min_fee, slip, participation, window, fill]
    execution_keys = (
        "open_bps",
        "close_bps",
        "minimum_fee",
        "slippage_bps",
        "participation_pct",
        "liquidity_window",
        "fill_price",
    )
    gr.Markdown("[图形工坊 · Agent 历史决策回放与多子策略组合](/app/?module=strategy&view=workshop)")
    with gr.Row():
        stop = gr.Button("取消实验")
        refresh = gr.Button("刷新目录与历史")
    selected = gr.Dropdown(label="历史运行", choices=[], interactive=True)
    status = gr.Markdown(elem_id="qlib-lab-status")
    training = gr.JSON(label="信号与训练指标")
    portfolio = gr.JSON(label="组合回测指标")
    returns = gr.Plot(label="组合净值与回撤")
    attribution = gr.Dataframe(headers=["measure", "value"], label="组合归因", interactive=False)
    export_files = gr.File(label="归因与净值下载", interactive=False, file_count="multiple")
    artifacts = gr.JSON(label="运行产物")
    timer = gr.Timer(2, active=False)

    def runs():
        return [
            (
                f"#{row['run_id']} · {row['params'].get('strategy_label') or row['params'].get('lab_phase', row['run_type'])} · {row['status']}",
                row["run_id"],
            )
            for row in QlibWorkflowService().list_runs()["items"]
            if row["params"].get("guided")
        ]

    def training_runs():
        rows = QlibWorkflowService().list_runs(run_type="workflow")["items"]
        return gr.update(
            choices=[
                (f"#{row['run_id']} · {row['params'].get('model')}", row["run_id"])
                for row in rows
                if row["status"] == "finished" and row["params"].get("lab_phase") == "training"
            ]
        )

    def load_models():
        catalog = model_catalog()
        available = [(label, key) for key, label, missing in catalog if not missing]
        unavailable = [f"{label} · 缺少 {', '.join(missing)}" for _, label, missing in catalog if missing]
        if available:
            available.extend(
                (row["label"], key)
                for key, row in lab_settings()["signal_profiles"].items()
                if row["kind"] == "reinforcement"
            )
        return gr.update(choices=available, value=available[0][1] if available else None), "\n\n".join(unavailable)

    def read(identifier):
        if not identifier:
            diagnostic = QlibWorkflowService().status()["diagnostic"]
            hint = "请选择数据集" if choices("datasets") else "缺少已登记的 Qlib 数据集"
            return f"Qlib {diagnostic['status']} · {hint}", {}, {}, None, [], None, [], gr.update(active=False)
        row = QlibWorkflowService().detail(int(identifier))
        message = f"#{identifier} · {row['status']}"
        params = row["params"]
        if params.get("strategy_label"):
            message += f" · {params['strategy_label']}"
            if params.get("training_id"):
                message += f" · 训练记录 #{params['training_id']}"
        if params.get("market"):
            message += f" · {str(params.get('region', '')).upper()} / {params['market']}"
        if params.get("signal_start"):
            message += f" · {params['signal_start']} 至 {params['signal_end']}"
        if row.get("error_msg"):
            message += "\n\n" + row["error_msg"]
        files = [{"type": item.get("artifact_type"), "name": item.get("title")} for item in row["artifacts"]]
        root = get_settings().data_dir.resolve() / "qlib" / "experiments"
        folder = Path(params.get("artifact_dir") or root).resolve()

        def artifact(name):
            path = (folder / name).resolve()
            return (
                path
                if row["status"] == "finished" and folder.parent == root and path.parent == folder and path.is_file()
                else None
            )

        curve, comparison, policy_path = (artifact(name) for name in ("equity.csv", "attribution.csv", "policy.json"))
        chart = None
        if curve:
            daily = pd.read_csv(curve)
            chart = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3])
            for key, label in (("equity", "组合净值"), ("benchmark_equity", "基准净值")):
                if key in daily:
                    chart.add_trace(go.Scatter(x=daily["date"], y=daily[key], name=label), row=1, col=1)
            chart.add_trace(go.Scatter(x=daily["date"], y=daily["drawdown"], name="回撤"), row=2, col=1)
            chart.update_yaxes(tickformat=".0%", row=2, col=1)
        fit = row["training_metrics"]
        if policy_path:
            fit = {**fit, **json.loads(policy_path.read_text(encoding="utf-8"))}
        return (
            message,
            fit,
            {**row["portfolio_metrics"], **({"execution": params["costs"]} if "costs" in params else {})},
            chart,
            pd.read_csv(comparison) if comparison else [],
            [str(path) for path in (comparison, curve) if path] or None,
            files,
            gr.update(active=row["status"] == "running"),
        )

    def submitted(row):
        identifier = row["run_id"]
        return gr.update(choices=runs(), value=identifier), *read(identifier)

    results = [status, training, portfolio, returns, attribution, export_files, artifacts, timer]

    def register_local(*values):
        identifier = register_dataset(*values)
        return values[-1], gr.update(choices=choices("datasets", values[-1]), value=identifier)

    def show_scope(identifier):
        if not identifier:
            return gr.update(choices=[], value=None, interactive=False), "请选择数据集。", *(None for _ in dates)
        profile, pools, calendar, suggestion = dataset_scope(identifier)
        coverage = f"{profile.get('region', 'cn').upper()} · {calendar[0]} 至 {calendar[-1]} · {len(calendar)} 个交易日"
        initial = profile.get("market", "all")
        return (
            gr.update(choices=pools, value=initial if initial in pools else pools[0], interactive=True),
            coverage,
            *suggestion,
        )

    registered = register.click(
        safe(register_local, cancel_outputs=2),
        [label, provider, market, index_symbol, region],
        [training_market, dataset],
    )
    scope_outputs = [training_pool, dataset_coverage, *dates]
    training_market.input(
        lambda region: (gr.update(choices=choices("datasets", region), value=None), *show_scope(None)),
        training_market,
        [dataset, *scope_outputs],
        queue=False,
    )
    for event in (dataset.input, apply_dataset.click, registered.success):
        event(safe(show_scope, cancel_outputs=8), dataset, scope_outputs, queue=False)
    train.click(
        safe(
            lambda dataset, model, pool, subset, *dates: submitted(
                launch_training(dataset, model, dates, pool, subset)
            ),
            cancel_outputs=len(results) + 1,
        ),
        [dataset, model, training_pool, train_selection, *dates],
        [selected, *results],
    )
    backtest.click(
        safe(
            lambda *values: submitted(
                launch_backtest(*values[:5], **dict(zip(("pool_snapshot", *execution_keys), values[5:], strict=True)))
            ),
            cancel_outputs=len(results) + 1,
        ),
        [source_run, strategy, backtest_start, backtest_end, benchmark, backtest_selection, *execution_inputs],
        [selected, *results],
    )
    rule_backtest.click(
        safe(
            lambda *values: submitted(
                launch_rule_backtest(
                    *values[:7], **dict(zip(("pool_snapshot", *execution_keys), values[7:], strict=True))
                )
            ),
            cancel_outputs=len(results) + 1,
        ),
        [
            dataset,
            training_pool,
            rule_profile,
            rule_strategy,
            *dates[-2:],
            rule_benchmark,
            rule_selection,
            *execution_inputs,
        ],
        [selected, *results],
    )
    models_refresh.click(safe(load_models, cancel_outputs=2), outputs=[model, model_availability], queue=False)
    refresh_training.click(safe(training_runs), outputs=source_run, queue=False)

    def show_backtest_scope(identifier):
        if not identifier:
            return "请选择已完成的训练记录。", None, None
        params = QlibWorkflowService().detail(int(identifier))["params"]
        first, last = params["signal_start"], params["signal_end"]
        coverage = " · ".join(
            part
            for part in (str(params.get("region") or "").upper(), params.get("market"), f"{first} 至 {last}")
            if part
        )
        return coverage, first, last

    source_run.input(
        safe(show_backtest_scope, cancel_outputs=3),
        source_run,
        [backtest_coverage, backtest_start, backtest_end],
        queue=False,
    )
    refresh.click(
        lambda market, chosen: (
            gr.update(
                choices=choices("datasets", market),
                value=chosen if chosen in {key for _, key in choices("datasets", market)} else None,
            ),
            gr.update(choices=runs()),
        ),
        inputs=[training_market, dataset],
        outputs=[dataset, selected],
        queue=False,
    )
    refresh.click(safe(read), inputs=selected, outputs=results, queue=False)
    refresh.click(safe(training_runs), outputs=source_run, queue=False)
    refresh.click(safe(load_models, cancel_outputs=2), outputs=[model, model_availability], queue=False)
    selected.input(safe(read), inputs=selected, outputs=results, queue=False)
    timer.tick(safe(read), inputs=selected, outputs=results, queue=False)
    stop.click(lambda key: cancel_lease(QLIB_TASK, int(key)) if key else None, inputs=selected, queue=False)
