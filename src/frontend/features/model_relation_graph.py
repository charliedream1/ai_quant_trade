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

CLI_PHASES = {
    "started": ("已启动", "Started"),
    "running": ("CLI 运行中", "CLI running"),
    "finished": ("已返回结果", "Result returned"),
    "failed": ("CLI 执行失败", "CLI failed"),
}


def cli_log_markup(entries):
    lines = []
    cli_open = False
    for row in entries:
        if row["kind"] == "cli":
            data = row["data"]
            phase = data["phase"]
            zh, en = CLI_PHASES.get(phase, ("状态已更新", "Status updated"))
            caption = f"{data['backend']} · #{data['call']}"
            cli_open = phase in {"started", "running"}
        elif row["kind"] == "error" and cli_open:
            zh, en = CLI_PHASES["failed"]
            caption = str(row["data"].get("error_type", ""))
            cli_open = False
        else:
            continue
        lines.append(
            f"<li><time>{escape(row['time'])}</time> {escape(caption)} "
            f'<span lang="zh">{escape(zh)}</span><span lang="en">{escape(en)}</span></li>'
        )
    if not lines:
        return ""
    return '<ol class="graph-cli-log no-i18n" aria-live="polite">' + "".join(lines[-40:]) + "</ol>"


def render_result(identifier, include_inferences):
    if not identifier:
        return MODEL_IDLE, {}, None, ""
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
    with gr.Group(elem_id="model-relation-panel") as panel:
        with gr.Column():
            gr.Markdown("点击生成后开始 CLI 研究。查看、筛选和导出使用已保存结果，图谱标明事实与推断。")
            with gr.Row():
                if symbol is None:
                    symbol = gr.Textbox(label="图谱标的", value="")
                backend = gr.Dropdown(
                    cli_choices(config()["providers"]), value=config()["default_backend"], label="图谱 CLI"
                )
                initial_model = catalog_config()["workbuddy_free_model"]
                model = gr.Dropdown(
                    [(initial_model, initial_model)],
                    value=initial_model,
                    allow_custom_value=True,
                    label="CLI 模型（留空使用默认值）",
                    elem_id="model-graph-cli-model",
                )
                reload_models = gr.Button("刷新模型", scale=0)
                effort = gr.Dropdown(["", "low", "medium", "high", "xhigh"], value="", label="思考强度")
            catalog_note = gr.Markdown()
            bind_cli_catalog(backend, model, reload_models, catalog_note, config()["default_backend"])
            with gr.Row():
                as_of = gr.Textbox(value=date.today().isoformat(), label="图谱截至日期")
                lookback = gr.Number(value=config()["limits"]["lookback_days"], precision=0, label="来源回看天数")
                depth = gr.Slider(1, config()["limits"]["rounds"], value=1, step=1, label="最大研究轮次")
            urls = gr.Textbox(label="公开原文链接（每行一条）", lines=3)
            with gr.Accordion("授权知识库证据", open=False):
                library = gr.Textbox(label="知识库（可选）")
                document_ids = gr.Textbox(label="文档 ID（逗号分隔，可选）")
                session = gr.Textbox(label="附件会话（可选）")
            with gr.Row():
                generate = gr.Button("用 Skill 生成图谱", variant="primary", elem_id="model-graph-generate")
                cancel = gr.Button("停止图谱研究", elem_id="model-graph-cancel")
                refresh = gr.Button("刷新图谱进度")
                check = gr.Button("检查 CLI 可用性")
            status = gr.HTML(MODEL_IDLE, elem_id="model-graph-status")
            providers = gr.JSON(label="CLI 可用状态")
            identifier = gr.Textbox(label="图谱运行 ID", elem_id="model-graph-run-id")
            opened_identifier = gr.State("")
            polling = gr.Timer(value=1, active=False)
            ready = gr.Textbox(value="", interactive=False, elem_classes=["route-control"])
            history = gr.Dropdown([], label="历史图谱", interactive=True)
            history_refresh = gr.Button("刷新图谱历史")
            include = gr.Checkbox(label="显示模型推断及过期候选", value=False, elem_id="model-graph-include")
            with gr.Accordion("图谱研究事件", open=False):
                events = gr.JSON(label="图谱研究进度")
            with gr.Accordion("CLI 运行日志", open=True):
                cli_log = gr.HTML(elem_id="model-graph-cli-log")
            view = gr.Button("打开已保存图谱", elem_id="model-graph-open")
            plot = gr.Plot(label="个股关系图谱与证据", elem_id="model-graph-plot")
            evidence = gr.HTML(elem_id="model-graph-evidence", elem_classes=["no-i18n"])
            result = gr.JSON(label="已保存图谱结果", elem_classes=["no-i18n"])
            export = gr.Button("导出当前图谱", elem_id="model-graph-export")
            artifact = gr.File(label="下载图谱 JSON")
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
                return (
                    row["run_id"],
                    graph_status(row, model=True),
                    gr.update(active=True),
                    "",
                    None,
                    "",
                    {},
                    "",
                    row["run_id"],
                )

            generate.click(
                safe(start, cancel_outputs=9),
                inputs=[symbol, backend, model, effort, as_of, lookback, depth, urls, library, document_ids, session],
                outputs=[identifier, status, polling, ready, plot, evidence, result, cli_log, opened_identifier],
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
                    return gr.skip(), gr.skip(), gr.update(active=False), gr.skip(), gr.skip()
                if not key:
                    return MODEL_IDLE, [], gr.update(active=False), gr.skip(), ""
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
                    cli_log_markup(entries),
                )

            polling.tick(
                safe(poll, cancel_outputs=5),
                inputs=identifier,
                outputs=[status, events, polling, ready, cli_log],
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
                safe(poll, cancel_outputs=5),
                inputs=identifier,
                outputs=[status, events, polling, ready, cli_log],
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
            view_outputs = [status, result, plot, evidence]
            stale_outputs = [
                *view_outputs,
                cli_log,
                events,
                polling,
                ready,
                artifact,
                html_preview,
                html_file,
            ]

            def clear_open_graph(key, opened):
                if key == opened:
                    return tuple(gr.skip() for _ in stale_outputs)
                return MODEL_IDLE, {}, None, "", "", [], gr.update(active=False), "", None, "", None

            history.change(lambda key: key, inputs=history, outputs=identifier, queue=False)
            identifier.change(clear_open_graph, [identifier, opened_identifier], stale_outputs, queue=False)

            def open_saved_graph(key, include_inferences):
                entries = service.store.events(key) if key else []
                return (*render_result(key, include_inferences), cli_log_markup(entries), entries, key)

            view.click(
                safe(open_saved_graph, cancel_outputs=7),
                [identifier, include],
                [*view_outputs, cli_log, events, opened_identifier],
            )
            include.change(safe(render_result, cancel_outputs=4), [identifier, include], view_outputs)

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
                    "",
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
                    cli_log,
                ],
                queue=False,
            )
    return panel
