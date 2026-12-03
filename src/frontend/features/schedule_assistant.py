"""Shared AI job drafting panel for automation and the AI Workbench."""

from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import gradio as gr

from src.agent.model_catalog import list_models
from src.scheduler.assistant import ScheduleAssistant, assistant_config

from ..common.callbacks import safe


def render_schedule_assistant(service):
    with gr.Accordion("AI 配置定时任务", open=False):
        request = gr.Textbox(
            label="用自然语言描述任务",
            placeholder="例如：工作日北京时间早上九点采集新闻",
            lines=2,
        )
        model = gr.Dropdown(
            choices=[("默认模型", 0)],
            value=0,
            label="模型 API",
            interactive=True,
        )
        with gr.Row():
            refresh_models = gr.Button("刷新模型列表")
            draft_button = gr.Button("生成任务草稿", variant="primary")
        preview = gr.HTML()
        with gr.Row():
            remote_code = gr.Textbox(label="手机端草稿 ID")
            remote_load = gr.Button("查看手机端草稿")
        selected = gr.State("")
        status = gr.Markdown()
        save_button = gr.Button("确认保存为停用任务", interactive=False)
        refreshed_jobs = gr.State(None)

        def refresh():
            choices = [("默认模型", 0)] + [(row["name"], row["id"]) for row in list_models() if row["enabled"]]
            return gr.update(choices=choices, value=0)

        def show(draft):
            identifier = draft.get("draft_id", "")
            enabled = bool(identifier and not draft.get("job_id"))
            if identifier:
                local_time = datetime.fromisoformat(draft["next_run_utc"].replace("Z", "+00:00")).astimezone(
                    ZoneInfo(draft["timezone"])
                )
                label = assistant_config()["tasks"][draft["job_type"]]["label"]
                name = escape(draft["name"])
                cron = escape(draft["cron_utc"])
                markup = (
                    f"<div><strong>{name}</strong> · {label}"
                    f"<p>预计首次运行 · <time>{local_time:%Y-%m-%d %H:%M %Z}</time></p>"
                    f"<p>Cron (UTC) · <code>{cron}</code></p></div>"
                )
            else:
                markup = "<p>" + escape(draft.get("clarification", "")) + "</p>"
            return markup, identifier, gr.update(interactive=enabled)

        def generate(text, model_id):
            return show(ScheduleAssistant().generate(text, model_id or None))

        def load(identifier):
            return show(ScheduleAssistant().review(str(identifier or "").strip()))

        def save(identifier):
            job_id = ScheduleAssistant().save(identifier)
            return f"定时任务 #{job_id} 已保存，状态为停用。", "", gr.update(interactive=False), service.jobs()

        refresh_models.click(safe(refresh), outputs=model, queue=False)
        for event, callback, inputs in (
            (draft_button.click, generate, [request, model]),
            (remote_load.click, load, remote_code),
        ):
            event(
                lambda: ("", "", gr.update(interactive=False), ""),
                outputs=[preview, selected, save_button, status],
                queue=False,
            ).then(safe(callback, cancel_outputs=3), inputs=inputs, outputs=[preview, selected, save_button])
        save_button.click(
            safe(save, cancel_outputs=4), inputs=selected, outputs=[status, selected, save_button, refreshed_jobs]
        )
    return refreshed_jobs
