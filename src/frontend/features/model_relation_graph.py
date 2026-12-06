"""Explicit Skill graph actions; read/filter/export never regenerate a result."""

from html import escape
from uuid import uuid4

import gradio as gr

from src.agent.cli_catalog import catalog_config
from src.agent.composer_config import cli_choices, composer_config
from src.core.exceptions import BusinessError
from src.core.page_work import CURRENT_PAGE
from src.data import current_market
from src.engine.insights.execution import public_feedback
from src.engine.market.model_graph.config import config
from src.engine.market.model_graph.service import GraphResearchService
from src.engine.market.model_graph.topology import branch_edges, branch_view, paths
from src.frontend.common.callbacks import safe
from src.frontend.common.composer_catalog import bind_cli_catalog
from src.frontend.service.graph_progress import MODEL_IDLE, READY, RUNNING, graph_status, status_label
from src.frontend.service.model_relation_visuals import model_relation_figure
from src.frontend.service.stock_research import matches_security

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


def render_result(identifier, include_inferences, branch, language="zh"):
    if not identifier:
        return MODEL_IDLE, {}, None, ""
    service = GraphResearchService()
    row = service.detail(identifier)
    if row["status"] not in {"completed", "partial"}:
        return graph_status(row, model=True), {}, None, ""
    graph = service.result(identifier, include_inferences)
    depth = graph.get("requested_depth", row["request"]["depth"])
    actual = graph.get("achieved_depth", max(node.get("layer", 0) for node in graph["nodes"]))
    counts: dict[int, int] = {}
    for node in graph["nodes"]:
        layer = node.get("layer", 0)
        counts[layer] = counts.get(layer, 0) + 1
    layers = " · ".join(
        f"第 {layer} 层 {count} 个" if language == "zh" else f"L{layer} {count}"
        for layer, count in sorted(counts.items())
    )
    reasons = config()["ui"]["stop_reasons"]
    zh, en = (
        reasons.get(graph.get("stop_reason"), ("", "")) if actual < depth or row["status"] == "partial" else ("", "")
    )
    coverage = branch_edges(graph)
    labels = config()["ui"]["branch_labels"]
    locale = 0 if language == "zh" else 1
    counts_text = "".join(
        f"<li><strong>{escape(label[locale])}</strong> <span>{len(coverage.get(key, []))}</span></li>"
        for key, label in labels.items()
    )
    model_calls = graph.get("model_calls_attempted", len(graph.get("calls", [])))
    summary = (
        f'<div class="model-graph-summary no-i18n"><strong>{escape(row["request"]["symbol"])}</strong>'
        f" · {escape(row['request']['market'])} · {escape(row['request']['as_of'])}<br>"
        f"{bilingual(f'公司关系 {actual}/{depth} 层', f'Company relationships {actual}/{depth} layers')} · {layers}"
        f"{f'<p>{bilingual(zh, en)}</p>' if zh else ''}"
        f"<p>{bilingual(f'模型调用 {model_calls} 次', f'Model calls {model_calls}')}</p>"
        f'<ul class="model-graph-coverage">{counts_text}</ul></div>'
    )
    graph = branch_view(graph, branch or "all")
    figure = model_relation_figure(graph, row["request"]["symbol"], language)
    return (
        summary,
        graph,
        figure,
        evidence_markup(graph, language=language),
    )


def bilingual(zh, en):
    return f'<span lang="zh">{escape(zh)}</span><span lang="en">{escape(en)}</span>'


def path_markup(graph, nodes, language):
    parts = []
    for key, edges in paths(graph).items():
        if not edges:
            continue
        node = nodes[key]
        layer = f"第 {node['layer']} 层" if language == "zh" else f"L{node['layer']}"
        parts.append(
            f'<details data-graph-path="{escape(key)}"><summary>{layer} · {escape(node["name"])}</summary><ol>'
        )
        for edge in edges:
            title = f"{nodes[edge['source']]['name']} → {nodes[edge['target']]['name']}"
            parts.append(
                f'<li><button type="button" data-graph-open-edge="{edge["edge_id"]}">{escape(title)}</button></li>'
            )
        parts.append("</ol></details>")
    return "".join(parts)


def evidence_markup(graph, interactive=True, language="zh"):
    parts = []
    sources = {row["id"]: row for row in graph.get("evidence", [])}
    nodes = {row["id"]: row for row in graph["nodes"]}
    for edge in graph.get("edges", []):
        relation = config()["relations"][edge["relation_type"]]
        connector = " ↔ " if relation["direction"] == "undirected" else " → "
        header = escape(nodes[edge["source"]]["name"] + connector + nodes[edge["target"]]["name"])
        labels = config()["ui"]["evidence_labels"]
        zh, en = labels["expired" if edge["expired"] else edge["classification"]]
        label = (
            bilingual(f"{relation['zh']} · {zh}", f"{relation['label']} · {en}")
            if interactive
            else escape(f"{relation['zh']} · {zh}" if language == "zh" else f"{relation['label']} · {en}")
        )
        parts.append(f'<details data-graph-evidence="{escape(edge["edge_id"])}"><summary>{header} · {label}</summary>')
        parts.append(f"<p>{escape(edge['description'])}</p>")
        parts.append("<p>" + escape(edge.get("review_reason", "")) + "</p>")
        if edge.get("data_source") == "listing_record":
            parts.append("<p>" + ("上市公司公开资料" if language == "zh" else "Public listing record") + "</p>")
        elif edge.get("data_source") == "issuer_disclosure":
            parts.append(
                "<p>"
                + ("财报原文中的明确关系" if language == "zh" else "Explicit relationship in issuer notes")
                + "</p>"
            )
        for original in edge["evidence_items"]:
            parts.append("<blockquote>" + escape(original["quote"]) + "</blockquote>")
            if original.get("report_period"):
                stamp = ("报告期 " if language == "zh" else "Report period ") + original["report_period"]
            elif original["published_at"]:
                stamp = ("发布日期 " if language == "zh" else "Published ") + original["published_at"]
            else:
                stamp = ("采集日期 " if language == "zh" else "Observed ") + str(original.get("first_seen_at") or "")[
                    :10
                ]
            parts.append("<p>" + escape(stamp) + "</p>")
            if original.get("report_period") and original.get("published_at"):
                publication = "发布日期 " if language == "zh" else "Published "
                parts.append(f"<p>{publication}{escape(original['published_at'])}</p>")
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
                    (
                        "<details><summary>原文上下文</summary><pre>"
                        if language == "zh"
                        else "<details><summary>Frozen original context</summary><pre>"
                    )
                    + escape(source["text"])
                    + "</pre></details>"
                )
        parts.append("</details>")
    if not parts:
        return (
            "<p>这个维度暂无可核实的关系。</p>"
            if language == "zh"
            else "<p>No supported relationships in this branch.</p>"
        )
    navigation = f'<div class="model-graph-paths">{path_markup(graph, nodes, language)}</div>' if interactive else ""
    return navigation + "".join(parts)


def render_model_graph_panel(symbol=None):
    service = GraphResearchService()
    policy = config()
    default_backend = policy["default_backend"]
    default_model = catalog_config()["workbuddy_free_model"] if default_backend == "workbuddy" else ""
    backends = {key: label for label, key in cli_choices(policy["providers"])}

    def selection_summary(provider, name):
        label = backends.get(provider, provider)
        return f"{label} · {name}" if name else label

    with gr.Group(elem_id="model-relation-panel") as panel:
        with gr.Column():
            with gr.Row():
                if symbol is None:
                    symbol = gr.Textbox(label="图谱标的", value="")
                depth = gr.Radio(
                    policy["ui"]["depth_choices"],
                    value=policy["limits"]["default_depth"],
                    label="公司关系层数",
                    elem_id="model-graph-depth",
                    interactive=True,
                )
                generate = gr.Button("用 Skill 生成图谱", variant="primary", elem_id="model-graph-generate")
                cancel = gr.Button("停止图谱研究", elem_id="model-graph-cancel", elem_classes=["route-control"])
            provider_summary = gr.Markdown(selection_summary(default_backend, default_model))
            status = gr.HTML(MODEL_IDLE, elem_id="model-graph-status")
            with gr.Accordion("高级设置", open=False) as advanced:
                with gr.Row():
                    backend = gr.Dropdown(cli_choices(policy["providers"]), value=default_backend, label="图谱 CLI")
                    model = gr.Dropdown(
                        [default_model] if default_model else [],
                        value=default_model or None,
                        allow_custom_value=True,
                        label="CLI 模型（留空使用默认值）",
                        elem_id="model-graph-cli-model",
                    )
                    reload_models = gr.Button("刷新模型", scale=0)
                    effort = gr.Dropdown(choices=[], value=None, label="思考强度", visible=False)
                catalog_note = gr.Markdown()
                with gr.Row():
                    as_of = gr.Textbox(label="图谱截至日期", placeholder="YYYY-MM-DD")
                    lookback = gr.Number(value=policy["limits"]["lookback_days"], precision=0, label="来源回看天数")
                urls = gr.Textbox(label="公开原文链接（每行一条）", lines=2)
                with gr.Accordion("授权知识库证据", open=False):
                    library = gr.Textbox(label="知识库（可选）")
                    document_ids = gr.Textbox(label="文档 ID（逗号分隔，可选）")
                    session = gr.Textbox(label="附件会话（可选）")
            bind_cli_catalog(backend, model, reload_models, catalog_note, default_backend, load_event=advanced.expand)
            efforts = composer_config()["backends"]

            def effort_options(provider):
                choices = [value for value in efforts[provider]["efforts"] if value] if provider != "workbuddy" else []
                return gr.update(choices=choices, value=None, visible=bool(choices))

            backend.change(effort_options, inputs=backend, outputs=effort, queue=False)
            backend.change(selection_summary, [backend, model], provider_summary, queue=False)
            model.change(selection_summary, [backend, model], provider_summary, queue=False)
            identifier = gr.Textbox(label="图谱运行 ID", elem_id="model-graph-run-id", elem_classes=["route-control"])
            language = gr.Textbox(value="zh", elem_id="model-graph-language", elem_classes=["route-control"])
            opened_identifier = gr.State("")
            polling = gr.Timer(value=1, active=False)
            ready = gr.Textbox(value="", interactive=False, elem_classes=["route-control"])
            with gr.Accordion("历史图谱", open=False, elem_id="model-graph-history-panel") as history_panel:
                history = gr.Dropdown([], label="历史图谱", interactive=True, elem_id="model-graph-history")
            with gr.Row(elem_id="model-graph-filters"):
                branch = gr.Radio(
                    policy["expansion"]["branches"],
                    value="all",
                    label="关系视图",
                    elem_id="model-graph-branch",
                    interactive=True,
                )
                include = gr.Checkbox(
                    label="显示模型推断及过期候选", value=False, elem_id="model-graph-include", interactive=True
                )
            gr.HTML(
                bilingual("左右滑动查看完整图谱", "Swipe horizontally to explore the graph"),
                elem_id="model-graph-scroll-hint",
                elem_classes=["no-i18n"],
            )
            with gr.Column(elem_id="model-graph-viewport", min_width=0):
                plot = gr.Plot(elem_id="model-graph-plot", elem_classes=["no-i18n"], show_label=False)
            with gr.Accordion("关系路径与证据", open=True, elem_id="model-graph-evidence-panel"):
                evidence = gr.HTML(elem_id="model-graph-evidence", elem_classes=["no-i18n"])
            with gr.Accordion("CLI 运行日志", open=True, elem_id="model-graph-log-panel"):
                cli_log = gr.HTML(elem_id="model-graph-cli-log")
                events = gr.State([])
            result = gr.State({})
            with gr.Accordion("导出图谱", open=False, elem_id="model-graph-downloads"):
                with gr.Row():
                    export = gr.Button("导出当前图谱", elem_id="model-graph-export")
                    html_export = gr.Button("保存关系图谱 HTML", elem_id="model-graph-html-export")
                artifact = gr.File(label="下载图谱 JSON")
                html_preview = gr.HTML(elem_id="model-graph-html-preview")
                html_file = gr.File(label="关系图谱 HTML")

            def start(target, provider, name, reasoning, end, days, rounds, public_urls, lib, ids, attachment, locale):
                request = {
                    "symbol": target,
                    "market": current_market(),
                    "backend": provider,
                    "model_name": name,
                    "reasoning_effort": reasoning or "",
                    "as_of": end,
                    "lookback_days": int(days),
                    "depth": int(rounds),
                    "urls": [url.strip() for url in public_urls.splitlines() if url.strip()],
                    "library_name": lib,
                    "document_ids": [int(item.strip()) for item in ids.split(",") if item.strip()],
                    "session_id": attachment,
                    "language": locale,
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

            def submit(*args):
                try:
                    return start(*args)
                except (ValueError, BusinessError, OSError) as exc:
                    return (
                        "",
                        f'<p role="alert">{escape(public_feedback(str(exc)))}</p>',
                        gr.update(active=False),
                        "",
                        None,
                        "",
                        {},
                        "",
                        "",
                    )

            generate.click(
                lambda: '<p role="status">正在提交图谱任务…</p>',
                outputs=status,
                queue=False,
            ).then(
                safe(submit, cancel_outputs=9),
                inputs=[
                    symbol,
                    backend,
                    model,
                    effort,
                    as_of,
                    lookback,
                    depth,
                    urls,
                    library,
                    document_ids,
                    session,
                    language,
                ],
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

            def cancel_run(key):
                if not key:
                    return gr.skip()
                row = service.store.cancel(key)
                return graph_status(row, model=True, stopping=row["status"] in RUNNING)

            cancel.click(safe(cancel_run), inputs=identifier, outputs=status, queue=False, show_progress="hidden")
            history_panel.expand(
                safe(
                    lambda target, locale: gr.update(
                        choices=[
                            (
                                f"{row['request']['symbol']} · {status_label(row['status'], locale)} · "
                                f"{row['request']['as_of']} · {row['created_at']}",
                                row["run_id"],
                            )
                            for row in service.store.history()
                            if matches_security(row["request"], target, current_market())
                        ]
                    )
                ),
                inputs=[symbol, language],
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

            identifier.change(clear_open_graph, [identifier, opened_identifier], stale_outputs, queue=False)

            def open_saved_graph(key, include_inferences, selected_branch, locale):
                entries = service.store.events(key) if key else []
                return (
                    *render_result(key, include_inferences, selected_branch, locale),
                    cli_log_markup(entries),
                    entries,
                    key,
                    key or "",
                    gr.update(active=False),
                    None,
                    "",
                    None,
                )

            history.input(
                safe(open_saved_graph, cancel_outputs=12),
                [history, include, branch, language],
                [
                    *view_outputs,
                    cli_log,
                    events,
                    opened_identifier,
                    identifier,
                    polling,
                    artifact,
                    html_preview,
                    html_file,
                ],
                queue=False,
            )
            for control in (include, branch):
                control.input(
                    safe(render_result, cancel_outputs=4),
                    [identifier, include, branch, language],
                    view_outputs,
                    queue=False,
                )

            def relocalize(key, include_inferences, selected_branch, locale):
                if not key or service.detail(key)["status"] not in READY:
                    return (gr.skip(),) * 4
                return render_result(key, include_inferences, selected_branch, locale)

            language.change(
                safe(relocalize, cancel_outputs=4), [identifier, include, branch, language], view_outputs, queue=False
            )

            def render_ready(completed, key, include_inferences, selected_branch, locale):
                if not completed or completed != key:
                    return gr.skip(), gr.skip(), gr.skip(), gr.skip()
                return render_result(key, include_inferences, selected_branch, locale)

            ready.change(
                safe(render_ready, cancel_outputs=4),
                inputs=[ready, identifier, include, branch, language],
                outputs=view_outputs,
                queue=False,
                show_progress="hidden",
            )

            def export_saved(key):
                service.store.result(key)
                return str(service.store.directory(key) / "graph.json")

            export.click(safe(export_saved), inputs=identifier, outputs=artifact)

            def save_html(key, with_inferences, selected_branch, locale):
                row = service.detail(key)
                graph = branch_view(service.result(key, with_inferences), selected_branch)
                locale = "en" if locale == "en" else "zh"
                label = "关系图谱报告" if locale == "zh" else "Relationship report"
                title = escape(f"{row['request']['symbol']} · {row['request']['as_of']} · {label}")
                document = (
                    f'<!doctype html><html lang="{locale}"><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f"<title>{title}</title><main><h1>{title}</h1>{evidence_markup(graph, interactive=False, language=locale)}</main></html>"
                )
                mode = "-with-inferences" if with_inferences else ""
                suffix = (
                    f"-{selected_branch}"
                    if selected_branch in dict(policy["expansion"]["branches"]).values() and selected_branch != "all"
                    else ""
                )
                filename = f"report{suffix}{mode}{'-en' if locale == 'en' else ''}.html"
                path = service.store.directory(key) / filename
                temporary = path.with_name(f"{uuid4().hex}.pending")
                temporary.write_text(document, encoding="utf-8")
                temporary.replace(path)
                return (
                    f'<iframe sandbox title="{label}" srcdoc="{escape(document)}" style="width:100%;height:440px;border:0"></iframe>',
                    str(path),
                )

            html_export.click(
                safe(save_html), inputs=[identifier, include, branch, language], outputs=[html_preview, html_file]
            )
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
