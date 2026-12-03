"""Best-effort terminal publication after a domain state has been committed."""

from loguru import logger

from .config import config, target
from .store import NotificationStore


def terminal_task(repo, source, identifier, status, stamp=None):
    try:
        cfg = config()
        if not cfg["enabled"]:
            return
        if status in cfg["completed"]:
            kind, label = "success", "task_done"
        elif status in cfg["failed"] or status in cfg["partial"]:
            kind = "warning"
            label = "task_partial" if status in cfg["partial"] else "task_failed"
        else:
            return
        destination = target(source if source in {"backtest", "job"} else "report", identifier)
        if source == "job":
            execution = repo.get("job_executions", int(identifier))
            destination["job_id"] = str(execution["job_id"])
        NotificationStore(repo).publish(
            source,
            identifier,
            kind,
            f"{cfg['sources'][source]} #{identifier} · {cfg['ui'][label]}",
            cfg["ui"]["task_message"],
            destination,
            stamp,
        )
    except Exception as exc:
        logger.warning("Terminal notification unavailable | source={} error_type={}", source, type(exc).__name__)


def backtest_finished(repo, identifier):
    try:
        row = repo.get("backtest_tasks", identifier)
        terminal_task(repo, "backtest", identifier, row["status"], row.get("finished_at"))
    except Exception as exc:
        logger.warning("Backtest notification unavailable | error_type={}", type(exc).__name__)
