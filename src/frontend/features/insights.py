"""Small, lazy report panel within AI workspace insights."""

import gradio as gr

from src.agent.composer_config import cli_choices, default_cli_backend
from src.engine.insights.config import insight_config
from src.engine.insights.service import InsightReportService
from src.frontend.common.callbacks import safe
from src.frontend.common.composer_catalog import bind_cli_catalog
from src.frontend.handlers import DomainHandler


def render_insights(service: DomainHandler, load_event=None) -> None:
    config = insight_config()
    ui, defaults = config["ui"], config["defaults"]
    default_backend = default_cli_backend()
    gr.Markdown(f"### {ui['title']}\n\n{ui['intro']}")
    with gr.Row():
        with gr.Column(scale=1, min_width=250):
            backend = gr.Dropdown(
                cli_choices({row["id"] for row in config["backends"]}, api="api"),
                value=default_backend,
                label=ui["backend"],
                interactive=True,
            )
            market_button = gr.Button(config["tasks"]["market_review"]["label"], variant="primary")
            symbol = gr.Textbox(label=ui["symbol"], placeholder=ui["symbol_placeholder"], interactive=True)
            stock_button = gr.Button(config["tasks"]["single_stock_analysis"]["label"], variant="primary")
            with gr.Accordion(ui["model_settings"], open=False):
                model_id = gr.Dropdown(
                    service.research_team_model_choices(), value=0, label=ui["api_model"], interactive=True
                )
                with gr.Row():
                    model_name = gr.Dropdown([], label=ui["cli_model"], interactive=False)
                    refresh_models = gr.Button("刷新模型", scale=0)
                catalog_note = gr.Markdown()
                bind_cli_catalog(backend, model_name, refresh_models, catalog_note, default_backend, load_event)
                effort = gr.Dropdown(
                    ui["effort_choices"], value=ui["effort_choices"][0], label=ui["effort"], interactive=True
                )
                timeframe = gr.Dropdown(
                    [(row["label"], row["id"]) for row in ui["timeframe_choices"]],
                    value=defaults["timeframe"],
                    label=ui["timeframe"],
                    interactive=True,
                )
                end_date = gr.Textbox(label=ui["end_date"], interactive=True)
            history = gr.Dropdown(label=ui["history"], choices=[], interactive=True)
            refresh = gr.Button(ui["refresh_history"])
            open_history = gr.Button(ui["load_history"], elem_id="ai-insight-open-history")
        with gr.Column(scale=4, min_width=400):
            status = gr.Textbox(label=ui["status"], value=ui["ready"], interactive=False)
            with gr.Accordion(ui["progress"], open=True):
                process = gr.Textbox(
                    label=ui["progress"], value=ui["process_empty"], lines=9, max_lines=16, interactive=False
                )
            preview = gr.HTML()
            with gr.Row():
                download = gr.File(label=ui["download"], interactive=False)
                events_file = gr.File(label=ui["download_events"], interactive=False)
    inputs = [backend, symbol, model_id, model_name, effort, timeframe, end_date]
    outputs = [status, process, preview, download, events_file, history]
    timer = gr.Timer(defaults["poll_seconds"], active=False)

    def submit(kind, *args):
        result = next(service.insight_run(kind, *args, background=True))
        return (*result, gr.update(active=bool(result[-1].get("value"))))

    for button, kind in ((market_button, "market_review"), (stock_button, "single_stock_analysis")):
        button.click(
            safe(lambda *values, report=kind: submit(report, *values), cancel_outputs=7),
            inputs=inputs,
            outputs=[*outputs, timer],
            concurrency_id="insight-reports",
            concurrency_limit=2,
        )

    def open_run(run_id):
        if not run_id:
            return (*([gr.skip()] * len(outputs)), gr.update(active=False))
        running = InsightReportService().detail(run_id)["status"] == "running"
        return *service.insight_open(run_id), gr.update(active=running)

    refresh.click(safe(service.insight_history), outputs=history, queue=False)
    for event in (open_history.click, timer.tick):
        event(safe(open_run, cancel_outputs=7), inputs=history, outputs=[*outputs, timer], queue=False)
