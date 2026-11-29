"""Guided Qlib experiments with progress and recorded metrics."""

from pathlib import Path

import gradio as gr
import pandas as pd
import plotly.express as px

from src.core.config import get_settings
from src.core.task_control import cancel_lease
from src.engine.research.qlib_lab import (
    dataset_scope,
    lab_settings,
    launch_backtest,
    launch_training,
    model_catalog,
    register_dataset,
)
from src.engine.research.qlib_workflow import QLIB_TASK, QlibWorkflowService

from ..common.callbacks import safe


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
                    [("全部市场", ""), ("A 股", "cn"), ("美股", "us")], value="", label="实验市场"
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
            dates = []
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
            train = gr.Button("开始训练", variant="primary")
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
            backtest = gr.Button("运行回测", variant="primary")
    with gr.Row():
        stop = gr.Button("取消实验")
        refresh = gr.Button("刷新目录与历史")
    selected = gr.Dropdown(label="历史运行", choices=[], interactive=True)
    status = gr.Markdown(elem_id="qlib-lab-status")
    training = gr.JSON(label="信号与训练指标")
    portfolio = gr.JSON(label="组合回测指标")
    returns = gr.Plot(label="组合净值与回撤")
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
        return gr.update(choices=available, value=available[0][1] if available else None), "\n\n".join(unavailable)

    def read(identifier):
        if not identifier:
            diagnostic = QlibWorkflowService().status()["diagnostic"]
            hint = "请选择数据集" if choices("datasets") else "缺少已登记的 Qlib 数据集"
            return f"Qlib {diagnostic['status']} · {hint}", {}, {}, None, [], gr.update(active=False)
        row = QlibWorkflowService().detail(int(identifier))
        message = f"#{identifier} · {row['status']}"
        params = row["params"]
        if params.get("strategy_label"):
            message += f" · {params['strategy_label']} · 训练记录 #{params['training_id']}"
        if row.get("error_msg"):
            message += "\n\n" + row["error_msg"]
        files = [{"type": item.get("artifact_type"), "name": item.get("title")} for item in row["artifacts"]]
        root = get_settings().data_dir.resolve() / "qlib" / "experiments"
        curve = next(
            (Path(item["path"]).resolve() for item in row["artifacts"] if item.get("title") == "equity.csv"), None
        )
        chart = None
        if curve and curve.is_relative_to(root) and curve.is_file():
            chart = px.line(pd.read_csv(curve), x="date", y=["equity", "drawdown"])
        return (
            message,
            row["training_metrics"],
            row["portfolio_metrics"],
            chart,
            files,
            gr.update(active=row["status"] == "running"),
        )

    def submitted(row):
        identifier = row["run_id"]
        return gr.update(choices=runs(), value=identifier), *read(identifier)

    results = [status, training, portfolio, returns, artifacts, timer]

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
            lambda dataset, model, pool, *dates: submitted(launch_training(dataset, model, dates, pool)),
            cancel_outputs=7,
        ),
        [dataset, model, training_pool, *dates],
        [selected, *results],
    )
    backtest.click(
        safe(lambda *values: submitted(launch_backtest(*values)), cancel_outputs=7),
        [source_run, strategy, backtest_start, backtest_end, benchmark],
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
