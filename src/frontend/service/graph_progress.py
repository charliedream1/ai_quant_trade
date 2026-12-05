"""Render bounded graph stages from worker status and timestamps."""

from datetime import datetime, timezone
from html import escape

RUNNING = {"queued", "running"}
READY = {"completed", "partial"}
RULE_IDLE = "点击「查询关系」开始构建图谱。"
MODEL_IDLE = "Select a CLI and click Generate Skill graph to begin."
RULE_STAGES = {
    "Resolving security": (10, "正在识别标的"),
    "Reading relationship sources": (20, "正在读取关系来源"),
    "Target quote loaded": (30, "标的行情已读取"),
    "Membership sources loaded": (45, "板块成分已读取"),
    "Peer and news branches completed": (65, "同类标的和新闻已核对"),
    "Ownership and peer membership branches completed": (85, "股权与同业关系已核对"),
}
MODEL_STAGES = {
    "sources_started": (15, "Reading evidence", "正在读取证据"),
    "source_read": (25, "Checking original sources", "正在核对原始来源"),
    "search_candidates": (35, "Reviewing discovered sources", "正在检查检索结果"),
    "planner": (40, "Planning research", "正在制定研究计划"),
    "extract": (60, "Extracting relationships", "正在抽取关系"),
    "repair": (70, "Repairing extraction", "正在修正抽取结果"),
    "validation_repair": (75, "Validating graph evidence", "正在校验关系证据"),
    "review": (85, "Reviewing graph evidence", "正在复核图谱证据"),
    "graph_reviewed": (90, "Graph reviewed", "图谱证据已复核"),
}


def graph_status(row, events=(), *, model=False, rendering=False, stopping=False):
    status = row["status"]
    stage = row.get("stage") or ("Starting graph worker" if status in RUNNING else "")
    percent, zh = RULE_STAGES.get(stage, (5, "正在启动图谱任务"))
    if model:
        for event in events:
            kind = event["kind"]
            key = event["data"].get("stage") if kind == "model_call" else kind
            if key in MODEL_STAGES:
                step, stage, zh = MODEL_STAGES[key]
                percent = max(percent, step)
    if rendering:
        percent, stage, zh = 95, "Rendering graph", "正在绘制图谱"
    if stopping:
        stage, zh = "Stopping graph work", "正在停止图谱任务"
    timestamp = row.get("created_at")
    seconds = row.get("duration_ms", 0) // 1000
    if timestamp and status in RUNNING:
        seconds = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds()))
    details = [escape(status), escape(stage), f"{seconds} s"]
    reason = row.get("error_message") or row.get("reason")
    if reason:
        details.append(escape(str(reason)))
    if not (rendering or status in RUNNING):
        if status in READY:
            details.append("100%")
        return f"<p role='status'>{' · '.join(filter(None, details))}</p>"
    cancel_id = "model-graph-cancel" if model else "rule-graph-cancel"
    cancel = (
        f'<button type="button" data-graph-cancel="{cancel_id}">'
        '<span lang="zh">取消</span><span lang="en">Cancel</span></button>'
        if not (rendering or stopping)
        else ""
    )
    return (
        f'<div class="graph-task-progress" role="status"><strong>{percent}%</strong>'
        f'<span lang="zh">{escape(zh)}</span><span lang="en">{escape(stage)}</span>'
        f'<progress value="{percent}" max="100" aria-label="Graph progress"></progress>'
        f"<small>{seconds} s</small>{cancel}</div>"
    )
