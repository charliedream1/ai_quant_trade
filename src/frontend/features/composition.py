"""Lazily rendered strategy workshop, using the shared domain execution path."""

from typing import Any

import gradio as gr
import pandas as pd
import yaml

from src.agent.composer_config import cli_choices
from src.core.research_periods import research_periods
from src.data import current_market
from src.engine.market.resource_pool import ResourcePoolService
from src.frontend.common.callbacks import safe
from src.frontend.common.composer_catalog import bind_cli_catalog
from src.frontend.service.graph_documents import document_payload
from src.frontend.service.graph_protocol import graph_patch, layout_identity, sequence
from src.strategy.composition.config import config, templates
from src.strategy.research_data.config import research_config

from .agent_strategy_controls import render_agent_controls
from .backtest_pools import render_pool_picker
from .composition_editor import render_editor
from .composition_graph import render_graph
from .execution_costs import render_execution_controls
from .strategy_authoring import PRIVATE_EVENT, render_authoring


def render_composition(service):
    cfg = config()
    ui = cfg["ui"]
    first = next(row for row in templates() if row["id"] == cfg["defaults"]["default_template"])
    with gr.Row(elem_id="strategy-workshop-presets"):
        preset = gr.Dropdown(
            service.pipeline_templates(),
            value=first["id"],
            label=ui["template"],
            interactive=True,
            elem_id="pipeline-preset",
        )
        load = gr.Button(ui["load"], scale=0, min_width=104)
    route_version = gr.Textbox(label="定位冻结版本", elem_id="pipeline-route-version", elem_classes=["route-control"])
    definition = gr.Textbox(
        value=yaml.safe_dump(first["definition"], allow_unicode=True, sort_keys=False),
        label=ui["definition"],
        lines=16,
        interactive=True,
        render=False,
    )
    pipeline_id = gr.Number(label=ui["pipeline_id"], precision=0, interactive=True, render=False)
    version_id = gr.Number(label=ui["version_id"], precision=0, interactive=True, render=False)
    run_id = gr.Textbox(label="运行ID", interactive=True, render=False)
    with gr.Row(elem_id="strategy-workshop-canvas"):
        with gr.Column(scale=1, min_width=178, elem_id="strategy-workshop-starters"):
            author = gr.Button("AI 编写策略", size="sm", variant="primary", elem_id="strategy-author-open")
            gr.Markdown("### 快速构建")
            starters = [
                (
                    entry["template"],
                    gr.Button(entry["label"], size="sm", elem_id=f"strategy-starter-{entry['template']}"),
                )
                for entry in cfg["workshop_starters"]
            ]
        with gr.Column(scale=6, min_width=300):
            author_panel = gr.Accordion("AI 编写策略", open=False, visible=False, elem_id="strategy-author-panel")
            graph_control = render_graph(service, definition, version_id, pipeline_id, run_id, preset, first["id"])
    backtest = gr.Button("回测已保存版本", elem_id="strategy-workshop-backtest", scale=0)
    graph_enabled = graph_control is not None
    if graph_control is None:
        graph_control = gr.State(None)
    status = gr.Textbox(label=ui["status"], value=ui["no_result"], interactive=False)
    with gr.Accordion("运行策略", open=False, elem_id="strategy-workshop-run") as run_panel:
        with gr.Row():
            mode = gr.Dropdown([tuple(row) for row in ui["modes"]], value="screen", label=ui["mode"], interactive=True)
            market_options = [
                (label, key) for key, label in (("CN", "A 股"), ("US", "美股")) if key in cfg["defaults"]["instruments"]
            ]
            run_market = gr.Dropdown(
                market_options,
                value=current_market() if current_market() in dict(market_options).values() else None,
                label="运行市场",
                elem_id="workshop-run-market",
                interactive=True,
            )
            pool = gr.Dropdown([], label="运行股票池", elem_id="workshop-run-pool", interactive=True)
            refresh_pools = gr.Button("刷新股票池", scale=0)
        with gr.Row():
            symbols = gr.Textbox(label=ui["symbols"], interactive=True)
            backend = gr.Dropdown(
                cli_choices({row[1] for row in ui["backends"]}, api="api"),
                value="api",
                label=ui["backend"],
                interactive=True,
            )
        with gr.Row():
            start = gr.DateTime(
                label=ui["start"], include_time=False, type="string", interactive=True, elem_id="workshop-range-start"
            )
            end = gr.DateTime(
                label=ui["end"], include_time=False, type="string", interactive=True, elem_id="workshop-range-end"
            )
            benchmark = gr.Textbox(label="归因基准 ID", placeholder="留空使用策略或股票池基准")
        with gr.Accordion("训练、验证与测试区间", open=False):
            gr.Markdown("固定训练在验证期结束时冻结模型，供测试期回测使用。规则策略可直接回测。")
            model_fit = gr.Dropdown(
                [("滚动训练", "rolling"), ("固定训练与样本外测试", "fixed")],
                value="rolling",
                label="模型训练方式",
                interactive=True,
            )
            phase = gr.Dropdown(
                [("单次日期范围", "range"), ("训练期", "train"), ("验证期", "validation"), ("测试期", "test")],
                value="range",
                label="评估阶段",
                interactive=True,
            )
            split_dates: list[gr.DateTime] = []
            for phase_name, name in (("train", "训练"), ("validation", "验证"), ("test", "测试")):
                with gr.Row():
                    split_dates.extend(
                        gr.DateTime(
                            label=f"{name}{label}",
                            include_time=False,
                            type="string",
                            elem_id=f"workshop-{phase_name}-{point}",
                        )
                        for point, label in (("start", "开始"), ("end", "结束"))
                    )

        def pool_context(market, mode_value, phase_value, fit_value, range_start, snapshot, *dates):
            starts = {"train": dates[0], "validation": dates[2], "test": dates[4]}
            if mode_value == "train" or fit_value == "fixed":
                before = starts["train"]
            else:
                before = starts.get(phase_value, range_start)
            return {"market": market, "before": before, "snapshot_id": snapshot}

        execution_costs = render_execution_controls(service, definition=definition)
        agent_controls = render_agent_controls()
        with gr.Accordion("日期、模型与模拟账户", open=False):
            snapshot_id = gr.Textbox(label="行情快照ID（可选；重用已归档真实行情）", interactive=True)
            model_id = gr.Number(label=ui["model_id"], value=0, precision=0, interactive=True)
            with gr.Row():
                model_name = gr.Dropdown([], label=ui["model_name"], interactive=False)
                refresh_models = gr.Button("刷新模型", scale=0)
            catalog_note = gr.Markdown()
            bind_cli_catalog(backend, model_name, refresh_models, catalog_note, "api")
            effort = gr.Dropdown(
                ["", "low", "medium", "high", "xhigh"], value="", label=ui["reasoning"], interactive=True
            )
            account_id = gr.Number(label=ui["account"], precision=0, interactive=True)
            refresh_decision = gr.Checkbox(label=ui["refresh_decision"], value=False, interactive=True)
            replay_ids = gr.Textbox(label="回放决定ID（逗号分隔；仅使用已保存的当时决定）", interactive=True)
            monitor = gr.Checkbox(label=ui["monitor"], value=False, interactive=True)
            enable = gr.Button("保存监控状态")
            reset = gr.Button(ui["risk_reset"])
        selected_pool = render_pool_picker(
            [run_market, mode, phase, model_fit, start, snapshot_id, *split_dates],
            pool_context,
            period_outputs=(start, end),
            symbol_limit=cfg["defaults"]["max_symbols"],
        )
        with gr.Accordion(research_config()["ui"]["title"], open=False):
            gr.Markdown(research_config()["ui"]["intro"])
            gr.Markdown("[资料格式与策略原理](/help-docs/usage/strategy_extensions/)")
            research_file = gr.File(
                label=research_config()["ui"]["file"], file_types=[".json"], elem_id="pipeline-research-file"
            )
            import_research = gr.Button(research_config()["ui"]["import"], elem_id="pipeline-research-import")
            research_coverage = gr.JSON(label=research_config()["ui"]["inspect"], elem_id="pipeline-research-coverage")
            import_research.click(
                safe(service.pipeline_research_import),
                inputs=research_file,
                outputs=[snapshot_id, research_coverage],
            )
        with gr.Row():
            run = gr.Button(ui["run"], variant="primary")
            cancel = gr.Button(ui["cancel"])
        gr.Markdown("[Qlib 实验 · 规则信号与强化学习](/app/?module=strategy&view=qlib)")
    with gr.Accordion("历史运行", open=False, elem_id="strategy-workshop-history"):
        with gr.Row():
            history = gr.Dropdown(label="历史运行", choices=[], interactive=True)
            refresh = gr.Button(ui["refresh"])
            open_history = gr.Button(ui["open"])
    with gr.Accordion("运行结果", open=False, elem_id="strategy-workshop-results"):
        run_id.render()
        with gr.Accordion(ui["events"], open=False):
            process = gr.Textbox(label=ui["events"], lines=8, max_lines=16, interactive=False)
        html = gr.HTML()
        report = gr.File(label=ui["report"], interactive=False, visible=False)
    with gr.Accordion("策略定义与发布", open=False, elem_id="strategy-workshop-publish"):
        definition.render()
        variant = gr.Dropdown(
            list(first["definition"]["variants"]), value="baseline", label="参数方案", interactive=True
        )
        overrides = gr.Textbox(value="{}", label=ui["overrides"], lines=3, interactive=True)
        preview = gr.Button(ui["validate"])
        resolved = gr.Textbox(label="生效预览（不训练、不调用模型）", lines=8, interactive=False)
        pipeline_id.render()
        version_id.render()
        publish = gr.Button(ui["publish"])
    with gr.Accordion("高级编辑", open=not graph_enabled, elem_id="strategy-workshop-advanced"):
        render_editor(service, definition, version_id, (graph_control, pipeline_id, run_id) if graph_enabled else None)
        with gr.Accordion("组件、参数及风险目录", open=False):
            gr.Dataframe(value=pd.DataFrame(service.pipeline_components()), interactive=False)
    preset.change(
        lambda selected: gr.update(open=str(selected or "").startswith("agent_")),
        inputs=preset,
        outputs=agent_controls.panel,
        queue=False,
    )
    outputs = [status, process, html, report, run_id, account_id, version_id]

    def pools_for_market(value):
        pools = ResourcePoolService().list_pools(value)
        choices = [(row["name"], row["id"]) for row in pools if row["symbol_count"]]
        return gr.update(choices=choices, value=None)

    for action in (refresh_pools.click, run_market.input, run_panel.expand):
        action(safe(pools_for_market), inputs=run_market, outputs=pool, queue=False)

    def _open_saved_backtest(selected_version):
        if not selected_version:
            raise gr.Error("请先保存或载入一个策略版本。")
        return gr.update(open=True), "backtest"

    backtest.click(
        _open_saved_backtest,
        inputs=version_id,
        outputs=[run_panel, mode],
        queue=False,
    )
    if graph_enabled:

        def _open_version(key, graph):
            selected = "version:" + str(int(key))
            return (
                gr.update(choices=service.pipeline_templates(), value=selected),
                *service.pipeline_graph_load(selected, graph),
            )

        route_version.change(
            safe(_open_version),
            inputs=[route_version, graph_control],
            outputs=[preset, definition, variant, pipeline_id, version_id, status, graph_control],
            queue=False,
        )
    load_template = service.pipeline_graph_load if graph_enabled else service.pipeline_load
    graph_inputs = [graph_control] if graph_enabled else []
    template_outputs = [definition, variant, pipeline_id, version_id, status, *graph_inputs]
    load.click(
        safe(load_template, cancel_outputs=len(template_outputs)),
        inputs=[preset, *graph_inputs],
        outputs=template_outputs,
        queue=False,
    )
    starter_outputs = [preset, *template_outputs, overrides, resolved]
    for template_id, button in starters:
        button.click(
            safe(
                lambda *graph, selected=template_id: (selected, *load_template(selected, *graph), "{}", ""),
                cancel_outputs=len(starter_outputs),
            ),
            inputs=graph_inputs,
            outputs=starter_outputs,
            queue=False,
        )

    def apply_authored(row, *graph):
        text, origin = row["artifact"], "authoring:" + row["run_id"]
        variants = list((yaml.safe_load(text).get("variants") or {"baseline": {}}).keys())
        update: tuple[Any, ...] = ()
        if graph:
            prior = graph[0] or {}
            session, key = layout_identity(prior, origin=origin)
            value = document_payload(text)
            value.update(layout_session=session, layout_origin=origin, layout_key=key)
            update = (graph_patch("load", prior, sequence(), payload=value),)
        return (
            None,
            text,
            gr.update(choices=variants, value="baseline"),
            None,
            None,
            "",
            *update,
            "{}",
            "",
            row["market"],
            pools_for_market(row["market"]),
            None,
            gr.update(visible=False, open=False),
        )

    with author_panel:
        render_authoring(
            "graph",
            "strategy-author",
            apply_authored,
            graph_inputs,
            [*starter_outputs, run_market, pool, run_id, author_panel],
        )
    author.click(lambda: gr.update(visible=True, open=True), outputs=author_panel, queue=False, **PRIVATE_EVENT)
    preview.click(
        safe(service.pipeline_preview), inputs=[definition, overrides, variant], outputs=resolved, queue=False
    )
    publish.click(
        safe(service.pipeline_publish),
        inputs=[definition, overrides, variant, pipeline_id],
        outputs=[status, pipeline_id, version_id],
    )

    scope_inputs = [run_market, pool, selected_pool, phase, model_fit, benchmark, *split_dates]

    def _pipeline_run(*values):
        core = list(values[:17])
        offset = len(core) + len(scope_inputs)
        market, resource_pool, pool_snapshot, selected_phase, fitting, benchmark_id, *period_values = values[
            len(core) : offset
        ]
        split = offset + len(agent_controls.inputs)
        try:
            if market not in dict(market_options).values():
                raise ValueError("请选择策略引擎支持的运行市场")
            periods = None
            if selected_phase != "range" or fitting == "fixed" or core[5] == "train":
                if core[5] not in {"backtest", "replay", "train"}:
                    raise ValueError("分阶段评估仅支持训练、回测与回放")
                periods = research_periods(period_values)
                if core[5] == "train":
                    selected_phase, fitting = "train", "fixed"
                elif selected_phase == "range" and fitting == "fixed":
                    selected_phase = "test"
                core[10], core[11] = periods[selected_phase]
            yield from service.pipeline_run(
                *core,
                **agent_controls.parse(values[offset:split]),
                execution_costs=execution_costs.parse(values[split:]),
                market=market,
                resource_pool_id=None if pool_snapshot else resource_pool,
                pool_snapshot=pool_snapshot,
                evaluation_phase=selected_phase,
                experiment_periods=periods,
                model_fit=fitting,
                benchmark_id=benchmark_id,
            )
        except (ValueError, TypeError) as exc:
            yield str(exc), *(gr.skip() for _ in outputs[1:])

    for action in (run, open_history):
        action.click(
            fn=None,
            js="() => { document.querySelector('#strategy-workshop-results > .label-wrap:not(.open)')?.click(); }",
            queue=False,
        )

    run.click(
        safe(_pipeline_run),
        inputs=[
            definition,
            overrides,
            variant,
            version_id,
            symbols,
            mode,
            backend,
            model_id,
            model_name,
            effort,
            start,
            end,
            account_id,
            refresh_decision,
            replay_ids,
            snapshot_id,
            graph_control,
            *scope_inputs,
            *agent_controls.inputs,
            *execution_costs.inputs,
        ],
        outputs=outputs,
        concurrency_id="composition-runs",
        concurrency_limit=2,
    )
    cancel.click(safe(service.pipeline_cancel), inputs=run_id, outputs=status, queue=False)
    refresh.click(safe(service.pipeline_history), outputs=history, queue=False)
    open_history.click(safe(service.pipeline_open), inputs=history, outputs=outputs)
    enable.click(safe(service.pipeline_account_monitor), inputs=[account_id, monitor], outputs=status)
    reset.click(safe(service.pipeline_account_reset), inputs=account_id, outputs=status)
