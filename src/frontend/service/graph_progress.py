"""Render bounded graph stages from worker status and timestamps."""

from datetime import datetime, timezone
from html import escape

RUNNING = {"queued", "running"}
READY = {"completed", "partial"}
RULE_IDLE = "点击「查询关系」开始构建图谱。"
MODEL_IDLE = "Select a CLI and click Generate Skill graph to begin."
STAGES = {
    "sources_started": "Reading evidence",
    "source_read": "Checking original sources",
    "search_candidates": "Reviewing discovered sources",
    "validation_repair": "Validating graph evidence",
    "planner": "Planning research",
    "extract": "Extracting relationships",
    "repair": "Repairing extraction",
    "review": "Reviewing graph evidence",
}


def graph_status(row, events=()):
    status = row["status"]
    stage = row.get("stage") or ("Starting graph worker" if status in RUNNING else "")
    if events and status in RUNNING:
        kind = events[-1]["kind"]
        stage = STAGES.get(events[-1]["data"].get("stage") if kind == "model_call" else kind, stage)
    timestamp = row.get("created_at")
    seconds = row.get("duration_ms", 0) // 1000
    if timestamp and status in RUNNING:
        seconds = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds()))
    details = [escape(status), escape(stage), f"{seconds} s"]
    reason = row.get("error_message") or row.get("reason")
    if reason:
        details.append(escape(str(reason)))
    return f"<p role='status'>{' · '.join(filter(None, details))}</p>" + (
        "<progress aria-label='Graph processing'></progress>" if status in RUNNING else ""
    )
