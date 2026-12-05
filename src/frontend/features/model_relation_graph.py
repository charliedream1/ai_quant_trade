"""Explicit Skill graph actions; read/filter/export never regenerate a result."""

from datetime import date
from html import escape
from uuid import uuid4

import gradio as gr

from src.agent.cli_catalog import catalog_config
from src.agent.composer_config import cli_choices
from src.core.page_work import CURRENT_PAGE
from src.data import current_market
from src.engine.market.model_graph.config import config
from src.engine.market.model_graph.generation import availability
from src.engine.market.model_graph.service import GraphResearchService
from src.frontend.common.callbacks import safe
from src.frontend.common.composer_catalog import bind_cli_catalog
from src.frontend.service.graph_progress import MODEL_IDLE, READY, RUNNING, graph_status
from src.frontend.service.model_relation_visuals import model_relation_figure
from src.frontend.service.stock_research import matches_security

describe_status = graph_status


def render_result(identifier, include_inferences):
    service = GraphResearchService()
    row = service.detail(identifier)
    if row["status"] not in {"completed", "partial"}:
        return f"{identifier}: {row['status']}", {}, None, ""
    graph = service.result(identifier, include_inferences)
    figure = model_relation_figure(graph, row["request"]["symbol"])
    return (
        f"{row['request']['symbol']} · {row['request']['market']} · {row['request']['as_of']} · "
        f"{identifier}: {row['status']} · {len(graph['edges'])} visible edges",
        graph,
        figure,
        evidence_markup(graph),
    )


def evidence_markup(graph):
    parts = []
    sources = {row["id"]: row for row in graph.get("evidence", [])}
    for edge in graph.get("edges", []):
        header = escape(f"{edge['source']} → {edge['target']} · {edge['relation_type']} · {edge['classification']}")
        parts.append("<details><summary>" + header + "</summary><p>" + escape(edge["description"]) + "</p>")
        parts.append("<p>" + escape(edge.get("review_reason", "")) + "</p>")
        parts.append("<p>" + escape(edge.get("temporal_status", "")) + "</p>")
        for original in edge["evidence_items"]:
            parts.append("<blockquote>" + escape(original["quote"]) + "</blockquote>")
            parts.append("<p>" + escape(str(original["published_at"] or "Undated original; observed now")) + "</p>")
            if original["url"]:
                parts.append(
                    '<a target="_blank" rel="noopener noreferrer" href="'
                    + escape(original["url"], quote=True)
                    + '">'
                    + escape(original["title"])
                    + "</a>"
                )
            else:
                parts.append("<p>" + escape(original["title"]) + " · " + escape(original["source_id"]) + "</p>")
            source = sources.get(original["source_id"])
            if source:
                parts.append(
                    "<details><summary>Frozen original context</summary><pre>"
                    + escape(source["text"])
                    + "</pre></details>"
                )
        parts.append("</details>")
    return "".join(parts) or "<p>No supported edges in the current filter.</p>"


def render_model_graph_panel(symbol=None):
    service = GraphResearchService()
    # Keep original citations and English workflow labels out of substring translation.
    with gr.Group(elem_id="model-relation-panel", elem_classes=["no-i18n"]) as panel:
        with gr.Column(elem_classes=["no-i18n"]):
            gr.Markdown(config()["ui"]["help"])
            with gr.Row():
                if symbol is None:
                    symbol = gr.Textbox(label="Target stock", value="")
                backend = gr.Dropdown(
                    cli_choices(config()["providers"]), value=config()["default_backend"], label="Graph CLI backend"
                )
                initial_model = catalog_config()["workbuddy_free_model"]
                model = gr.Dropdown(
                    [(initial_model, initial_model)],
                    value=initial_model,
                    allow_custom_value=True,
                    label="CLI model (blank uses provider default)",
                    elem_id="model-graph-cli-model",
                )
                reload_models = gr.Button("刷新模型", scale=0)
                effort = gr.Dropdown(["", "low", "medium", "high", "xhigh"], value="", label="Reasoning effort")
            catalog_note = gr.Markdown()
            bind_cli_catalog(backend, model, reload_models, catalog_note, config()["default_backend"])
            with gr.Row():
                as_of = gr.Textbox(value=date.today().isoformat(), label="Graph as-of date")
                lookback = gr.Number(
                    value=config()["limits"]["lookback_days"], precision=0, label="Source lookback days"
                )
                depth = gr.Slider(1, config()["limits"]["rounds"], value=1, step=1, label="Maximum research rounds")
            urls = gr.Textbox(label="Original public URLs (one per line)", lines=3)
            with gr.Accordion("Authorized knowledge evidence", open=False):
                library = gr.Textbox(label="Knowledge library (optional)")
                document_ids = gr.Textbox(label="Selected document IDs (comma separated, optional)")
                session = gr.Textbox(label="Attachment session (optional)")
            with gr.Row():
                generate = gr.Button("Generate Skill graph", variant="primary", elem_id="model-graph-generate")
                cancel = gr.Button("Cancel graph research", elem_id="model-graph-cancel")
                refresh = gr.Button("Refresh graph status")
                check = gr.Button("Check CLI availability")
            status = gr.HTML(MODEL_IDLE, elem_id="model-graph-status")
            providers = gr.JSON(label="Actual provider availability")
            identifier = gr.Textbox(label="Graph run ID", elem_id="model-graph-run-id")
            polling = gr.Timer(value=1, active=False)
            ready = gr.Textbox(value="", interactive=False, elem_classes=["route-control"])
            history = gr.Dropdown([], label="Previous graph runs", interactive=True)
            history_refresh = gr.Button("Refresh graph history")
            include = gr.Checkbox(
                label="Include model inferences / expired candidates", value=False, elem_id="model-graph-include"
            )
            with gr.Accordion("Graph research events", open=False):
                events = gr.JSON(label="Graph research progress")
            view = gr.Button("Open saved graph", elem_id="model-graph-open")
            plot = gr.Plot(label="Evidence-grounded stock relationships", elem_id="model-graph-plot")
            evidence = gr.HTML(elem_id="model-graph-evidence")
            result = gr.JSON(label="Saved graph result")
            export = gr.Button("Export this saved graph", elem_id="model-graph-export")
            artifact = gr.File(label="Graph JSON export")
            html_export = gr.Button("保存关系图谱 HTML", elem_id="model-graph-html-export")
            html_preview = gr.HTML(elem_id="model-graph-html-preview")
            html_file = gr.File(label="关系图谱 HTML")

            def start(target, provider, name, reasoning, end, days, rounds, public_urls, lib, ids, attachment):
                request = {
                    "symbol": target,
                    "market": current_market(),
                    "backend": provider,
                    "model_name": name,
                    "reasoning_effort": reasoning,
                    "as_of": end,
                    "lookback_days": int(days),
                    "depth": int(rounds),
                    "urls": [url.strip() for url in public_urls.splitlines() if url.strip()],
                    "library_name": lib,
                    "document_ids": [int(item.strip()) for item in ids.split(",") if item.strip()],
                    "session_id": attachment,
                }
                row = service.start(request)
                return row["run_id"], graph_status(row, model=True), gr.update(active=True), "", None, "", {}

            generate.click(
                safe(start, cancel_outputs=7),
                inputs=[symbol, backend, model, effort, as_of, lookback, depth, urls, library, document_ids, session],
                outputs=[identifier, status, polling, ready, plot, evidence, result],
                queue=False,
                show_progress="hidden",
            )

            def poll(key):
                page = CURRENT_PAGE.get()
                if (
                    page
                    and page.view_label
                    and page.view_label not in {("market", "stock/relationships"), ("market", "relations")}
                ):
                    return gr.skip(), gr.skip(), gr.update(active=False), gr.skip()
                if not key:
                    return MODEL_IDLE, [], gr.update(active=False), gr.skip()
                row = service.detail(key)
                entries = service.store.events(key)
                return (
                    graph_status(
                        row,
                        entries,
                        model=True,
                        rendering=row["status"] in READY,
                        stopping=service.store.cancelled(key),
                    ),
                    entries,
                    gr.update(active=row["status"] in RUNNING),
                    key if row["status"] in READY else gr.skip(),
                )

            polling.tick(
                safe(poll, cancel_outputs=4),
                inputs=identifier,
                outputs=[status, events, polling, ready],
                queue=False,
                show_progress="hidden",
            )
            check.click(safe(availability), outputs=providers)

            def cancel_run(key):
                if not key:
                    return gr.skip()
                row = service.store.cancel(key)
                return graph_status(row, model=True, stopping=row["status"] in RUNNING)

            cancel.click(safe(cancel_run), inputs=identifier, outputs=status, queue=False, show_progress="hidden")
            refresh.click(
                safe(poll, cancel_outputs=4),
                inputs=identifier,
                outputs=[status, events, polling, ready],
                queue=False,
            )
            history_refresh.click(
                safe(
                    lambda target: gr.update(
                        choices=[
                            (
                                f"{row['request']['symbol']} · {row['status']} · "
                                f"{row['request']['as_of']} · {row['created_at']}",
                                row["run_id"],
                            )
                            for row in service.store.history()
                            if matches_security(row["request"], target, current_market())
                        ]
                    )
                ),
                inputs=symbol,
                outputs=history,
            )
            history.change(lambda key: key, inputs=history, outputs=identifier)
            view_outputs = [status, result, plot, evidence]
            for action in (view.click, include.change):
                action(safe(render_result, cancel_outputs=4), inputs=[identifier, include], outputs=view_outputs)

            def render_ready(completed, key, include_inferences):
                if not completed or completed != key:
                    return gr.skip(), gr.skip(), gr.skip(), gr.skip()
                status_text, *outputs = render_result(key, include_inferences)
                return status_text + " · 100%", *outputs

            ready.change(
                safe(render_ready, cancel_outputs=4),
                inputs=[ready, identifier, include],
                outputs=view_outputs,
                queue=False,
                show_progress="hidden",
            )

            def export_saved(key):
                service.store.result(key)
                return str(service.store.directory(key) / "graph.json")

            export.click(safe(export_saved), inputs=identifier, outputs=artifact)

            def save_html(key, with_inferences):
                row = service.detail(key)
                graph = service.result(key, with_inferences)
                title = escape(f"{row['request']['symbol']} · {row['request']['as_of']} · Relationship report")
                document = (
                    '<!doctype html><html lang="en"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f"<title>{title}</title><main><h1>{title}</h1>{evidence_markup(graph)}</main></html>"
                )
                filename = "report-with-inferences.html" if with_inferences else "report.html"
                path = service.store.directory(key) / filename
                temporary = path.with_name(f"{uuid4().hex}.pending")
                temporary.write_text(document, encoding="utf-8")
                temporary.replace(path)
                return (
                    f'<iframe sandbox title="Relationship report" srcdoc="{escape(document)}" style="width:100%;height:440px;border:0"></iframe>',
                    str(path),
                )

            html_export.click(safe(save_html), inputs=[identifier, include], outputs=[html_preview, html_file])
            symbol.change(
                lambda: (
                    "",
                    "",
                    [],
                    None,
                    "",
                    {},
                    gr.update(choices=[], value=None),
                    gr.update(active=False),
                    "",
                    None,
                    None,
                ),
                outputs=[
                    identifier,
                    status,
                    events,
                    plot,
                    evidence,
                    result,
                    history,
                    polling,
                    html_preview,
                    html_file,
                    artifact,
                ],
                queue=False,
            )
    return panel
