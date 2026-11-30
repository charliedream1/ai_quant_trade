"""Experiment configuration, durable steps, and saved results."""

import gradio as gr

from src.core.repository import Repository
from src.engine.backtest.benchmark_history import index_choices
from src.engine.backtest.config import backtest_config
from src.engine.execution.config import cost_config
from src.engine.research.qlib_lab import lab_settings
from src.engine.research.qlib_pool_selection import qlib_candidates, qlib_catalog, qlib_context, qlib_rank_history
from src.frontend.common.callbacks import safe
from src.strategy.workbench.configuration import Configuration
from src.strategy.workbench.service import Workbench

from .backtest_pools import render_pool_picker
from .workbench_results import comparison_view, render_result_panel

STEPS = {"data": "数据准备", "training": "训练", "backtest": "回测"}
STATUSES = {
    "queued": "排队中",
    "running": "运行中",
    "finished": "已完成",
    "blocked": "已阻塞",
    "failed": "失败",
    "cancelled": "已取消",
    "interrupted": "已中断",
    "timeout": "超时",
}
REMEMBER_EXPERIMENT = """(value) => {
    if (window.parent !== window) {
        window.parent.postMessage({type: "aiquant:context-edited", module: "strategy", view: "workbench",
            name: "experiment_id", value}, location.origin);
    } else {
        const url = new URL(location.href);
        if (value) url.searchParams.set("experiment_id", value);
        else url.searchParams.delete("experiment_id");
        history.replaceState({}, "", url);
    }
}"""
FIELDS = (
    "engine",
    "market",
    "source",
    "strategy_id",
    "version_id",
    "dataset",
    "native_pool",
    "signal",
    "portfolio",
    "symbols",
    "start_date",
    "end_date",
    "periods",
    "snapshot_id",
    "initial_capital",
    "benchmark",
    "cost_profile",
    "open_bps",
    "close_bps",
    "slippage_bps",
)


def _choices():
    repo = Repository()
    settings = lab_settings()
    return (
        [(row["name"], row["id"]) for row in repo.list("strategies")],
        [
            (f"{row['name']} · v{row['version']}", row["id"])
            for row in repo.db.query(
                "SELECT v.id,v.version,p.name FROM strategy_pipeline_versions v "
                "JOIN strategy_pipelines p ON v.pipeline_id=p.id ORDER BY v.id DESC"
            )
        ],
        [(entry["label"], key) for key, entry in settings["datasets"].items()],
        [
            (entry.get("label", key), key)
            for key, entry in {**settings["models"], **settings["signal_profiles"]}.items()
        ],
        [(entry["label"], key) for key, entry in settings["strategies"].items()],
    )


def _form():
    defaults = backtest_config()["quick"]
    sources = [("公开行情", "market"), ("历史预设", "historical_preset"), ("研究快照", "snapshot")]
    with gr.Row():
        engine = gr.Dropdown(
            [("普通回测", "event"), ("图形工坊", "composition"), ("Qlib", "qlib")],
            value="event",
            label="运行引擎",
            interactive=True,
        )
        market = gr.Dropdown(
            [("A 股", "CN"), ("美股", "US"), ("港股", "HK")], value="CN", label="实验市场", interactive=True
        )
        source = gr.Dropdown(
            sources,
            value="market",
            label="数据源",
            interactive=True,
        )
    with gr.Row(elem_classes=["workbench-fields"]):
        strategy = gr.Dropdown([], label="策略版本", interactive=True)
        version = gr.Dropdown([], label="已发布图形版本", visible=False, interactive=True)
        snapshot = gr.Textbox(label="研究快照 ID", placeholder="粘贴已导入的快照 ID", visible=False)
    with gr.Group(visible=False) as qlib:
        with gr.Row():
            dataset = gr.Dropdown([], label="Qlib 数据集", interactive=True)
            native_pool = gr.Dropdown([], label="Qlib 数据集股票池", interactive=True)
        with gr.Row():
            signal = gr.Dropdown([], label="Qlib 模型或统计信号", interactive=True, elem_classes=["no-i18n-values"])
            portfolio = gr.Dropdown([], label="Qlib 组合策略", interactive=True)
        with gr.Group(visible=False) as training_periods:
            gr.Markdown("#### 训练、验证与测试")
            periods: list[gr.Textbox] = []
            for label in ("训练", "验证", "测试"):
                with gr.Row(elem_classes=["workbench-fields"]):
                    periods.extend(
                        gr.Textbox(label=label + edge, placeholder="YYYY-MM-DD") for edge in ("开始", "结束")
                    )
    with gr.Row():
        symbols = gr.Textbox(label="标的代码", value=defaults["symbols"])
        first = gr.Textbox(label="回测开始日期", value=defaults["start_date"], placeholder="YYYY-MM-DD")
        last = gr.Textbox(label="回测结束日期", value=defaults["end_date"], placeholder="YYYY-MM-DD")
    with gr.Column() as ordinary_pool:
        selected_pool = render_pool_picker(
            [market, first], lambda active, start: {"market": active, "before": start}, period_outputs=(first, last)
        )
    with gr.Column(visible=False) as qlib_pool:
        qlib_selection = render_pool_picker(
            [dataset, native_pool, signal, periods[0], first],
            lambda dataset_id, pool, model, train, start: qlib_context(
                dataset=dataset_id, pool=pool, before=train if _trainable(model) else start
            ),
            catalog=qlib_catalog,
            load=qlib_candidates,
            screen=qlib_rank_history,
            title="从数据集筛选证券（可选）",
            native=True,
        )
    with gr.Accordion("资金与执行设置", open=False):
        with gr.Row():
            initial = gr.Number(label="初始资金", value=defaults["initial_capital"])
            benchmark = gr.Textbox(label="运行基准", visible=False)
        with gr.Row():
            profile = gr.Dropdown(
                [
                    ("沿用引擎默认费用", ""),
                    *((item["label"], key) for key, item in cost_config()["profiles"].items() if key != "inherit"),
                ],
                label="费用方案",
                value="",
                interactive=True,
            )
            open_fee = gr.Number(label="买入费率（基点）")
            close_fee = gr.Number(label="卖出费率（基点）")
            slippage = gr.Number(label="滑点（基点）")

    def select_engine(kind, previous):
        native = kind == "qlib"
        available = [("已登记的 Qlib 数据集", "qlib")] if native else sources
        current = previous if previous in dict(available).values() else available[0][1]
        return (
            gr.update(choices=available, value=current, visible=not native),
            gr.update(visible=kind == "event"),
            gr.update(visible=kind == "composition"),
            gr.update(visible=native),
            gr.update(visible=not native),
            gr.update(visible=native),
            gr.update(visible=not native and current != "historical_preset"),
            gr.update(visible=not native and current == "snapshot"),
            gr.update(visible=native),
            gr.update(visible=not native),
        )

    engine_fields = [source, strategy, version, qlib, ordinary_pool, qlib_pool, symbols, snapshot, benchmark, profile]
    engine.change(safe(select_engine, cancel_outputs=len(engine_fields)), [engine, source], engine_fields, queue=False)
    source.change(
        lambda value: (gr.update(visible=value == "snapshot"), gr.update(visible=value in {"market", "snapshot"})),
        source,
        [snapshot, symbols],
        queue=False,
    )
    signal.change(lambda value: gr.update(visible=_trainable(value)), signal, training_periods, queue=False)

    def dataset_options(value):
        if not value:
            return gr.update(choices=[], value=None), *[gr.skip()] * 9
        from src.engine.research.qlib_lab import dataset_scope

        info, pools, _, suggested = dataset_scope(value)
        return gr.update(choices=pools, value=info["market"]), *suggested, *suggested[-2:], info["region"].upper()

    dataset_outputs = [native_pool, *periods, first, last, market]
    dataset.input(safe(dataset_options, cancel_outputs=len(dataset_outputs)), dataset, dataset_outputs, queue=False)
    fields = [
        engine,
        market,
        source,
        strategy,
        version,
        dataset,
        native_pool,
        signal,
        portfolio,
        symbols,
        first,
        last,
        *periods,
        snapshot,
        initial,
        benchmark,
        profile,
        open_fee,
        close_fee,
        slippage,
    ]
    return fields, [selected_pool, qlib_selection], [strategy, version, dataset, signal, portfolio]


def _trainable(signal):
    if not signal:
        return False
    settings = lab_settings()
    return signal in settings["models"] or settings["signal_profiles"].get(signal, {}).get("kind") == "reinforcement"


def _configuration(values, pool, qlib_pool):
    values = list(values)
    periods = values[12:18]
    native = values[0] == "qlib"
    values[12:18] = [periods if native and _trainable(values[7]) else []]
    config = dict(zip(FIELDS, values, strict=True))
    config["pool_snapshot"] = qlib_pool if native else pool
    config["symbols"] = (
        []
        if native
        else [symbol.strip() for symbol in (config["symbols"] or "").replace("，", ",").split(",") if symbol.strip()]
    )
    for key in ("dataset", "native_pool", "signal", "portfolio", "benchmark", "cost_profile"):
        config[key] = config[key] or ""
    config["snapshot_id"] = config["snapshot_id"] or None
    if config["source"] != "snapshot":
        config["snapshot_id"] = None
    if native:
        config["cost_profile"] = ""
    else:
        for key in ("dataset", "native_pool", "signal", "portfolio", "benchmark"):
            config[key] = ""
    config["strategy_id"] = config["strategy_id"] if config["engine"] == "event" else None
    config["version_id"] = config["version_id"] if config["engine"] == "composition" else None
    return config


def _form_values(config):
    values = dict(config)
    values["symbols"] = ", ".join(values["symbols"])
    result = [values[key] for key in FIELDS]
    result[12:13] = values["periods"] or [""] * 6
    return result


def _step_display(detail):
    messages = []
    for key, label in STEPS.items():
        if key == "training" and not detail["requires_training"]:
            continue
        task = detail["steps"][key]
        status = (
            STATUSES.get(task["status"], task["status"])
            if task
            else ("可开始" if key in detail["available"] else "等待上一步")
        )
        messages.append(f"**{label}** · {status}")
    rows = [
        [
            row["id"],
            row["revision"],
            STEPS[row["kind"]],
            STATUSES.get(row["status"], row["status"]),
            row.get("progress"),
            row["artifact"].get("last_symbol", ""),
            row["error"],
        ]
        for row in detail["history"]
    ]
    available = [
        (f"#{row['id']} · v{row['revision']}", row["id"])
        for row in detail["history"]
        if row["kind"] == "backtest" and row["status"] == "finished"
    ]
    active = [
        (f"#{row['id']} · {STEPS[row['kind']]}", row["id"])
        for row in detail["history"]
        if row["status"] in {"queued", "running"}
    ]
    return " → ".join(messages), rows, available, active


def render_workbench(tab):
    session = gr.State(None)
    route = gr.Textbox(elem_id="workbench-route-experiment", elem_classes=["route-control"])
    route_open = gr.Button(elem_id="workbench-route-open", elem_classes=["route-control"])
    with gr.Row():
        experiments = gr.Dropdown([], label="已保存实验", interactive=True)
        refresh = gr.Button("刷新实验", scale=0, elem_id="workbench-refresh")
        new = gr.Button("新建实验", scale=0)
    status = gr.Markdown("选择已有实验，或填写配置并保存。", elem_classes=["workbench-progress"])
    with gr.Tabs():
        with gr.Tab("配置"):
            name = gr.Textbox(label="实验名称")
            form, pool_states, catalogs = _form()
            with gr.Row():
                save = gr.Button("保存配置", variant="primary")
                prepare = gr.Button("检查并准备数据", interactive=False, visible=False)
                train = gr.Button("开始训练", interactive=False, visible=False)
                backtest = gr.Button("开始实验回测", interactive=False, visible=False)
        with gr.Tab("运行与结果"):
            with gr.Row(visible=False) as active_work:
                running = gr.Dropdown([], label="正在运行的步骤", interactive=True)
                cancel = gr.Button("取消步骤", scale=0, interactive=False)
            with gr.Row():
                result = gr.Dropdown([], label="已完成回测", interactive=True)
                open_result = gr.Button("查看结果", scale=0, interactive=False)
            render_result_panel(open_result, session, result)
            with gr.Accordion("运行历史", open=False):
                monitor = gr.Dataframe(
                    headers=["步骤", "版本", "类型", "状态", "进度", "最新标的", "详情"], interactive=False
                )
            with gr.Accordion("数据覆盖范围", open=False):
                data_coverage = gr.JSON()
        with gr.Tab("版本对比"):
            with gr.Row():
                baseline = gr.Dropdown([], label="基线版本", interactive=True, elem_id="workbench-baseline")
                compared = gr.Dropdown(
                    [], label="待对比版本", multiselect=True, interactive=True, elem_id="workbench-comparisons"
                )
                benchmark = gr.Dropdown([], label="对比基准", interactive=True)
                compare = gr.Button("保存并对比", variant="primary", scale=0, interactive=False)
            with gr.Row():
                saved_compare = gr.Dropdown([], label="已保存对比", interactive=True)
                open_compare = gr.Button("打开对比", scale=0, interactive=False)
            with gr.Group(visible=False) as comparison_panel:
                comparison_status = gr.Markdown()
                comparison_curve = gr.Plot(show_label=False)
                comparison_metrics = gr.Dataframe(interactive=False, show_label=False)
                with gr.Accordion("版本配置差异", open=True):
                    difference_note = gr.Markdown()
                    differences = gr.Dataframe(
                        headers=["版本", "配置项", "基线值", "版本值"], interactive=False, show_label=False
                    )
                with gr.Accordion("各版本的原始区间与执行证据", open=False):
                    comparison_scope = gr.Dataframe(interactive=False, show_label=False)
    polling = gr.Timer(value=2, active=False)

    def directory(current):
        choices = [(row["name"], row["id"]) for row in Workbench().experiments()]
        return gr.update(choices=choices, value=current), *(gr.update(choices=items) for items in _choices())

    def restore(identifier):
        if not identifier:
            return None, "", None, None, "", gr.skip(), *[gr.skip()] * len(form)
        identifier = int(identifier)
        detail = Workbench().detail(identifier)
        values = _form_values(detail["configuration"])
        if values[0] == "qlib":
            from src.engine.research.qlib_lab import dataset_scope

            values[2] = gr.update(choices=[("已登记的 Qlib 数据集", "qlib")], value="qlib")
            _, pools, _, _ = dataset_scope(values[5])
            values[6] = gr.update(choices=pools, value=values[6] or None)
        else:
            for index in range(5, 9):
                values[index] = values[index] or None
        for index, choices in zip((3, 4, 5, 7, 8), _choices(), strict=True):
            value = values[index]
            values[index] = gr.update(choices=choices, value=value if value in dict(choices).values() else None)
        experiment_choices = [(item["name"], item["id"]) for item in Workbench().experiments()]
        return (
            [identifier, detail["revision"]],
            detail["name"],
            detail["configuration"]["pool_snapshot"] if values[0] != "qlib" else None,
            detail["configuration"]["pool_snapshot"] if values[0] == "qlib" else None,
            str(identifier),
            gr.update(choices=experiment_choices, value=identifier),
            *values,
        )

    def persist(current, title, pool, native_pool, *values):
        identifier, revision = current or (None, None)
        row = Workbench().save(title, _configuration(values, pool, native_pool), identifier, revision)
        choices = [(item["name"], item["id"]) for item in Workbench().experiments()]
        return [row["id"], row["revision"]], gr.update(choices=choices, value=row["id"]), str(row["id"])

    def update(current, chosen_result, chosen_compare, chosen_active, chosen_benchmark, chosen_baseline, chosen_saved):
        if not current:
            return (
                "选择已有实验，或填写配置并保存。",
                [],
                {},
                *[gr.update(choices=[], value=None)] * 6,
                *[gr.update(visible=False, interactive=False)] * 3,
                gr.update(active=False),
                gr.update(visible=False),
            )
        service = Workbench()
        detail = service.detail(current[0])
        text, rows, reports, active = _step_display(detail)
        if detail["revision"] != current[1]:
            text = "配置版本已更新，请重新打开实验。"
        latest = detail["revision"] == current[1]
        indices = index_choices(detail["configuration"]["market"])
        data = detail["steps"]["data"]
        comparisons = [
            (f"#{row['id']} · 基线 #{row['baseline_step']}", row["id"]) for row in service.comparisons(current[0])
        ]
        report_ids = set(dict(reports).values())
        busy = any(row and row["status"] in {"queued", "running"} for row in detail["steps"].values())
        if latest and busy:
            text += "  \n可在「运行与结果」查看进度和取消任务。"
        available_steps = set(detail["available"])
        next_step = next(
            (
                key
                for key in STEPS
                if key in available_steps and (not detail["steps"][key] or detail["steps"][key]["status"] != "finished")
            ),
            "backtest",
        )
        return (
            f"**{detail['name']} · v{detail['revision']}**  \n{text}",
            rows,
            data["artifact"] if data and data["status"] == "finished" else {},
            gr.update(choices=reports, value=chosen_result if chosen_result in report_ids else None),
            gr.update(
                choices=[(label, key) for label, key in reports if key != chosen_baseline],
                value=[item for item in chosen_compare or [] if item in report_ids and item != chosen_baseline],
            ),
            gr.update(choices=active, value=chosen_active if chosen_active in dict(active).values() else None),
            gr.update(
                choices=[(value, key) for key, value in indices.items()],
                value=chosen_benchmark if chosen_benchmark in indices else None,
            ),
            gr.update(choices=reports, value=chosen_baseline if chosen_baseline in report_ids else None),
            gr.update(choices=comparisons, value=chosen_saved if chosen_saved in dict(comparisons).values() else None),
            *(
                gr.update(
                    visible=key == next_step and key in available_steps,
                    interactive=latest and not busy and key in available_steps,
                )
                for key in STEPS
            ),
            gr.update(active=bool(active)),
            gr.update(visible=bool(active)),
        )

    update_inputs = [session, result, compared, running, benchmark, baseline, saved_compare]
    update_outputs = [
        status,
        monitor,
        data_coverage,
        result,
        compared,
        running,
        benchmark,
        baseline,
        saved_compare,
        prepare,
        train,
        backtest,
        polling,
        active_work,
    ]
    for trigger in (tab.select, refresh.click):
        trigger(safe(directory, cancel_outputs=1 + len(catalogs)), experiments, [experiments, *catalogs], queue=False)
    open_experiment = experiments.input(
        safe(restore, cancel_outputs=6 + len(form)),
        experiments,
        [session, name, *pool_states, route, experiments, *form],
        queue=False,
    )
    route_open.click(
        safe(restore, cancel_outputs=6 + len(form)),
        route,
        [session, name, *pool_states, route, experiments, *form],
        js="(value) => [document.querySelector('#workbench-route-experiment textarea')?.value || value]",
        queue=False,
    ).then(safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False)
    create_experiment = new.click(
        lambda: (None, "", None, None, gr.update(value=None), ""),
        outputs=[session, name, *pool_states, experiments, route],
        queue=False,
    )
    save_experiment = save.click(
        safe(persist, cancel_outputs=3), [session, name, *pool_states, *form], [session, experiments, route]
    )
    for event in (open_experiment, create_experiment, save_experiment):
        event.success(
            safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False
        ).success(fn=None, inputs=route, js=REMEMBER_EXPERIMENT, queue=False)

    for control, kind in zip((prepare, train, backtest), STEPS, strict=True):

        def launch(current, title, pool, native_pool, *values, step=kind):
            if not current:
                return
            workbench = Workbench()
            draft = workbench.store.revision(current[0], current[1])
            actual = Configuration.model_validate(_configuration(values, pool, native_pool)).model_dump(mode="json")
            if draft["configuration"] != actual or draft["name"] != title.strip():
                raise ValueError("请先保存本次修改，再运行下一步")
            workbench.start(current[0], current[1], step, refresh_data=step == "data")

        control.click(safe(launch, cancel_outputs=0), [session, name, *pool_states, *form]).then(
            safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False
        )
    polling.tick(safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False)
    cancel.click(
        safe(lambda current, step: Workbench().cancel(current[0], step), cancel_outputs=0), [session, running]
    ).then(safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False)
    for picker, button in ((running, cancel), (result, open_result), (saved_compare, open_compare)):
        picker.change(lambda value: gr.update(interactive=value is not None), picker, button, queue=False)

    def ready_to_compare(base, items):
        return gr.update(interactive=base is not None and any(item != base for item in items or []))

    for selection in (baseline, compared):
        selection.change(ready_to_compare, [baseline, compared], compare, queue=False)
    baseline.input(safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False)

    def compare_versions(current, base, items, index):
        if not current or not base or not items:
            raise ValueError("请选择基线和至少一个其他版本")
        if not [item for item in items if item != base]:
            raise ValueError("请选择至少一个与基线不同的版本")
        _, report = Workbench().save_comparison(current[0], list(dict.fromkeys([base, *items])), index or "")
        return comparison_view(report)

    compare_outputs = [
        comparison_panel,
        comparison_status,
        comparison_metrics,
        comparison_curve,
        comparison_scope,
        difference_note,
        differences,
    ]
    compare.click(
        safe(compare_versions, cancel_outputs=len(compare_outputs)),
        [session, baseline, compared, benchmark],
        compare_outputs,
    ).success(safe(update, cancel_outputs=len(update_outputs)), update_inputs, update_outputs, queue=False)

    def show_comparison(current, compare_id):
        if not current or not compare_id:
            raise ValueError("请选择已保存的对比")
        return comparison_view(Workbench().open_comparison(current[0], compare_id))

    open_compare.click(
        safe(show_comparison, cancel_outputs=len(compare_outputs)),
        [session, saved_compare],
        compare_outputs,
    )
    session.change(lambda: gr.update(visible=False), outputs=comparison_panel, queue=False)
