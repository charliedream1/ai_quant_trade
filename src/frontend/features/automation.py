"""Canonical scheduled jobs and mobile notification pages."""

import gradio as gr

from ..common.callbacks import safe
from ..common.components import table
from ..common.navigation import workspace_link
from ..constants import DEFAULT_JOB_PARAMS, JOB_TYPE_OPTIONS
from .channels import render_channels
from .schedule_assistant import render_schedule_assistant


def render_automation(service, load_event):
    with gr.Tab("自动化与通知"):
        with gr.Tabs(elem_classes=["module-tabs"]):
            with gr.Tab("定时任务"):
                render_scheduled_jobs(service, load_event)
            render_channels(tab_title="手机推送", load_event=load_event)


def render_scheduled_jobs(service, load_event):
    gr.Markdown("## 定时任务")
    with gr.Row():
        refresh = gr.Button("刷新任务", elem_classes=["page-refresh-btn"])
        identifier = gr.Number(label="任务 ID", precision=0, elem_id="automation-job-id")
        show_history = gr.Button("查看历史", elem_id="automation-load-history")
        trigger = gr.Button("立即执行")
        enable = gr.Button("启用")
        disable = gr.Button("停用")
    status = gr.Markdown(elem_classes=["status-strip"])
    jobs = table("任务列表", 320, elem_id="automation-job-list", compact=True)
    histories = table("执行历史", 300, elem_id="automation-job-history", compact=True)
    result_link = gr.HTML()
    ai_jobs = render_schedule_assistant(service)
    with gr.Accordion("手动创建定时任务", open=False):
        with gr.Row():
            title = gr.Textbox(label="任务名称")
            job_kind = gr.Dropdown(JOB_TYPE_OPTIONS, value="news_fetch", allow_custom_value=True, label="任务类型")
            cron = gr.Textbox(value="*/10 * * * *", label="Cron（UTC）")
            active = gr.Checkbox(value=False, label="启用")
        params = gr.Code(value=DEFAULT_JOB_PARAMS, language="json", label="任务参数")
        create = gr.Button("保存任务", variant="primary")
    load_event(safe(service.jobs), outputs=jobs, queue=False)
    refresh.click(safe(service.jobs), outputs=jobs, queue=False)
    ai_jobs.change(lambda rows: rows, inputs=ai_jobs, outputs=jobs, queue=False)
    create.click(safe(service.create_job, cancel_outputs=2), [title, job_kind, cron, params, active], [status, jobs])

    def history(value):
        from src.scheduler.executor import SchedulerService

        history_rows = service.job_histories(value)
        detail = SchedulerService().detail(int(value))
        links = {
            "news_fetch": ("查看市场新闻", "market", "analysis", "news"),
            "market_refresh": ("查看行情与板块", "market", "analysis", "quotes"),
            "report": ("打开报告库", "knowledge", "reports", ""),
        }
        target = links.get(detail["job_type"])
        return history_rows, workspace_link(*target[:3], tab=target[3]) if target else ""

    def selected(rows, event: gr.SelectData):
        index = event.index[0] if isinstance(event.index, (list, tuple)) else event.index
        identifier = int(rows.iloc[index]["job_id"])
        return identifier, *history(identifier)

    jobs.select(
        safe(selected, cancel_outputs=3), inputs=jobs, outputs=[identifier, histories, result_link], queue=False
    )
    show_history.click(
        safe(history, cancel_outputs=2), inputs=identifier, outputs=[histories, result_link], queue=False
    )
    for button, action in ((trigger, "trigger"), (enable, "enable"), (disable, "disable")):
        button.click(
            safe(lambda value, selected=action: service.job_action(value, selected), cancel_outputs=3),
            inputs=identifier,
            outputs=[status, jobs, histories],
        )
