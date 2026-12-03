"""Read the persisted execution status for a selected backtest."""

from src.core.redaction import redact_text
from src.engine.backtest.runner import BacktestRunner


def backtest_status(task_id):
    row = BacktestRunner().detail(int(task_id))
    state = row["status"]
    names = {
        "queued": "排队中",
        "running": "后台运行中",
        "finished": "已完成",
        "failed": "失败",
        "cancelled": "已取消",
        "timeout": "超时",
    }
    note = f"回测任务 #{int(task_id)} · {names.get(state, state)} · {row.get('progress') or 0}%"
    if row.get("error_msg"):
        note += " · " + redact_text(row["error_msg"])
    return state, note
