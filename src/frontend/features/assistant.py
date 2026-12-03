"""Gradio UI for the assistant domain."""

from __future__ import annotations

from typing import Any

import gradio as gr

from src.core.workspace_config import workspace_config

from ..common.assistant_context import ContextTurns, controls
from ..common.callbacks import safe as _safe
from ..common.components import supports_parameter as _supports_parameter
from ..common.components import table as _table
from ..common.composer import render_composer
from ..common.runtime_loader import runtime_loader_js
from ..handlers import DomainHandler


def render_floating_assistant(service: DomainHandler) -> None:
    settings = workspace_config()["assistant"]
    copy = settings["messages"]
    floating_button = gr.Button("AI", elem_id="ai-floating-button")
    with gr.Column(elem_id="ai-floating-panel"):
        gr.HTML(
            "<div class='ai-panel-header'><strong>AI 助手</strong>"
            "<button id='ai-floating-close' type='button' aria-label='关闭' title='关闭'>&times;</button></div>"
        )
        use_page, page_inputs, collect_context, context_badge = controls()
        turn_scope = gr.State({})
        turns = ContextTurns(collect_context, service.floating_send, service.floating_cli_chat_stream)
        with gr.Tabs():
            with gr.Tab("模型问答"):
                chatbot_options: dict[str, Any] = {
                    "label": "会话",
                    "height": 340,
                    "elem_id": "ai-chat-history",
                }
                if _supports_parameter(gr.Chatbot, "type"):
                    chatbot_options["type"] = "messages"
                if _supports_parameter(gr.Chatbot, "show_copy_button"):
                    chatbot_options["show_copy_button"] = True
                elif _supports_parameter(gr.Chatbot, "buttons"):
                    chatbot_options["buttons"] = ["copy"]
                ai_chat_history = gr.Chatbot(**chatbot_options)
                ai_chat_status = gr.Markdown("使用系统默认模型", elem_id="ai-chat-status")
                composer = render_composer(
                    "ai-chat", service.floating_models(), service.floating_models, load_event=floating_button.click
                )
                ai_chat_input, ai_chat_send = composer.text, composer.send
                ai_chat_session = gr.State(0)
                ai_chat_clear = gr.Button("新对话")

                for trigger in (ai_chat_input.submit, ai_chat_send.click):
                    trigger(
                        _safe(turns.send),
                        inputs=[
                            ai_chat_session,
                            ai_chat_input,
                            ai_chat_history,
                            composer.backend,
                            composer.attachments,
                            composer.model,
                            composer.reasoning,
                            composer.permission,
                            use_page,
                            turn_scope,
                            *page_inputs,
                        ],
                        outputs=[
                            ai_chat_session,
                            ai_chat_history,
                            ai_chat_input,
                            composer.attachments,
                            ai_chat_status,
                            context_badge,
                        ],
                    )
                ai_chat_clear.click(
                    lambda: (0, [], "", [], "新对话，尚未调用后台"),
                    outputs=[ai_chat_session, ai_chat_history, ai_chat_input, composer.attachments, ai_chat_status],
                    queue=False,
                )
            with gr.Tab("知识问答"):
                ai_kb_question = gr.Textbox(
                    label="问题",
                    lines=settings["question_lines"],
                    placeholder="输入知识库问题",
                    elem_id="floating-kb-question",
                )
                with gr.Accordion(copy["settings"], open=False):
                    with gr.Row():
                        ai_kb_category = gr.Number(label="分类 ID", precision=0)
                        ai_kb_top_k = gr.Slider(1, 10, value=5, step=1, label="引用数量")
                ai_kb_ask = gr.Button("提问", variant="primary", elem_id="floating-kb-ask")
                with gr.Tabs(elem_id="floating-kb-results"):
                    with gr.Tab("回答"):
                        ai_kb_answer = gr.Markdown(elem_id="floating-kb-answer")
                    with gr.Tab(copy["references"]):
                        gr.Markdown(copy["citation"])
                        ai_kb_sources = _table(
                            "引用来源", settings["references_height"], elem_id="floating-kb-sources", compact=True
                        )
                        full_citation = gr.HTML(elem_id="rag-file-reader")

                def citation(rows, event: gr.SelectData):
                    return service.floating_citation(rows, event.index[0])

                ai_kb_sources.select(_safe(citation), inputs=ai_kb_sources, outputs=full_citation, queue=False)

                def _ask(question, category, top_k, enabled, *values):
                    return service.floating_qa(question, category, top_k, collect_context(enabled, *values))

                ai_kb_ask.click(
                    _safe(_ask),
                    inputs=[ai_kb_question, ai_kb_category, ai_kb_top_k, use_page, *page_inputs],
                    outputs=[ai_kb_answer, ai_kb_sources],
                )
            with gr.Tab("CLI 助手") as cli_tab:
                ai_cli_history = gr.Chatbot(label="CLI 会话", height=300, elem_id="ai-cli-history")
                ai_cli_status = gr.Markdown(elem_id="ai-cli-status")
                cli = render_composer(
                    "ai-cli",
                    [],
                    cli_only=True,
                    load_event=cli_tab.select,
                )

                for trigger in (cli.text.submit, cli.send.click):
                    trigger(
                        _safe(turns.cli_send_with_options),
                        api_name="floating_cli_chat_stream",
                        inputs=[
                            cli.text,
                            ai_cli_history,
                            cli.backend,
                            cli.model,
                            cli.reasoning,
                            cli.permission,
                            use_page,
                            turn_scope,
                            *page_inputs,
                        ],
                        outputs=[ai_cli_history, cli.text, ai_cli_status],
                    )
    if _supports_parameter(gr.HTML, "js_on_load"):
        gr.HTML("", js_on_load=runtime_loader_js(), elem_id="ai-runtime-init")
