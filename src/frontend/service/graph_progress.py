"""Render bounded graph stages from worker status and timestamps."""

from datetime import datetime, timezone
from html import escape

from src.engine.market.model_graph.config import config

RUNNING = {"queued", "running"}
READY = {"completed", "partial"}
RULE_IDLE = "点击「查询关系」开始构建图谱。"
MODEL_IDLE = ""
RULE_STAGES = {
    "Resolving security": (10, "正在识别标的"),
    "Reading relationship sources": (20, "正在读取关系来源"),
    "Target quote loaded": (30, "标的行情已读取"),
    "Membership sources loaded": (45, "板块成分已读取"),
    "Peer and news branches completed": (65, "同类标的和新闻已核对"),
    "Ownership and peer membership branches completed": (85, "股权与同业关系已核对"),
}
MODEL_STAGES = {
    "provider_check": (8, "Checking CLI readiness", "正在检查 CLI 状态"),
    "sources_started": (15, "Reading evidence", "正在读取证据"),
    "dimension_sources": (20, "Loading company and exchange records", "正在读取公司与交易所资料"),
    "source_read": (25, "Checking original sources", "正在核对原始来源"),
    "search_candidates": (35, "Reviewing discovered sources", "正在检查检索结果"),
    "planner": (40, "Planning research", "正在制定研究计划"),
    "extract": (60, "Extracting relationships", "正在抽取关系"),
    "repair": (70, "Repairing extraction", "正在修正抽取结果"),
    "validation_repair": (75, "Validating graph evidence", "正在校验关系证据"),
    "review": (85, "Reviewing graph evidence", "正在复核图谱证据"),
    "graph_reviewed": (90, "Graph reviewed", "图谱证据已复核"),
}


def status_label(status, language):
    labels = config()["ui"]["statuses"]
    return labels.get(status, labels["failed"])[0 if language == "zh" else 1]


def graph_status(row, events=(), *, model=False, rendering=False, stopping=False):
    status = row["status"]
    stage = row.get("stage") or ("Starting graph worker" if status in RUNNING else "")
    percent, zh = RULE_STAGES.get(stage, (5, "正在启动图谱任务"))
    layer_text = ""
    if model:
        layer, total = 1, max(1, row.get("request", {}).get("depth", 1))
        for event in events:
            kind = event["kind"]
            key = event["data"].get("stage") if kind == "model_call" else kind
            if kind == "research_layer":
                layer, total = event["data"]["layer"], event["data"]["total"]
            if key in MODEL_STAGES:
                step, stage, zh = MODEL_STAGES[key]
                percent = max(percent, (90 * (layer - 1) + step) // total)
        layer_text = f'<span lang="zh">第 {layer}/{total} 层</span><span lang="en">Layer {layer}/{total}</span>'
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
        if model:
            safe_reason = escape(str(reason)) if reason else ""
            suffix = " · 100%" if status in READY else ""
            return (
                f'<p role="status" class="graph-localized no-i18n"><span lang="zh">{status_label(status, "zh")} · {seconds} 秒</span>'
                f'<span lang="en">{status_label(status, "en")} · {seconds} s</span>{suffix}'
                + (f"<small> · {safe_reason}</small>" if safe_reason else "")
                + "</p>"
            )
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
        f"{layer_text}"
        f'<progress value="{percent}" max="100" aria-label="Graph progress"></progress>'
        f'<small><span lang="zh">{seconds} 秒</span><span lang="en">{seconds} s</span></small>{cancel}</div>'
    )
