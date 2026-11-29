"""Versioned workbench recipes executed through registered research Skills."""

import json
import threading
from datetime import datetime, timezone
from uuid import UUID, uuid4

from src.core.config import get_settings
from src.core.task_control import TaskEvent, cancel_lease, lease_alive

from .catalog import preview, settings
from .service import LocalSkillService

KIND = "workbench_workflow"


def _folder(name):
    directory = get_settings().data_dir.resolve() / "workbench_workflows"
    if name:
        key = UUID(str(name)).hex
        return directory / key
    return directory


def _write(target, row):
    temp = target.with_name(uuid4().hex + ".pending")
    temp.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)


def _read(identifier, filename):
    return json.loads((_folder(identifier) / filename).read_text(encoding="utf-8"))


def validate(steps):
    policy = settings()["limits"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= policy["max_workbench_steps"]:
        raise ValueError("请配置一项或多项工作流步骤")
    for step in steps:
        if not isinstance(step, dict) or step.get("imports"):
            raise ValueError("请通过数据导入页面登记资料，再填写数据 ID")
        preview(step)


def save(title, steps):
    validate(steps)
    name = (title or "").strip()[:120]
    if not name:
        raise ValueError("请填写工作流名称")
    version = uuid4().hex
    directory = _folder(version)
    directory.mkdir(parents=True)
    _write(
        directory / "recipe.json",
        {
            "title": name,
            "steps": steps,
            "saved_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return version


def catalog(filename):
    keys = sorted(_folder(None).glob(f"*/{filename}"), key=lambda file: file.stat().st_mtime, reverse=True)
    return [
        (f"{row['title']} · {path.parent.name[:8]}", path.parent.name)
        for path in keys[: settings()["limits"]["workbench_history"]]
        if (row := json.loads(path.read_text(encoding="utf-8")))
    ]


def open_recipe(version):
    return _read(version, "recipe.json")


def _execute(identifier, row, task):
    service = LocalSkillService()
    target = _folder(identifier) / "run.json"
    watcher_stop = threading.Event()

    def cancel_current():
        while not watcher_stop.wait(settings()["limits"]["heartbeat_seconds"]):
            child = row.get("active")
            if child and task.is_set():
                service.store.cancel(child)

    watcher = threading.Thread(target=cancel_current, daemon=True)
    watcher.start()
    try:
        for step in row["steps"]:
            if task.is_set():
                break
            child = service.register(step)["run_id"]
            row["active"] = child
            _write(target, row)
            result = service.execute(child)
            row["results"].append({"skill": step["skill"], "run_id": child, "status": result["status"]})
            row["active"] = None
            _write(target, row)
            if result["status"] != "finished" and result["status"] != "completed":
                break
        row["status"] = (
            "cancelled"
            if task.is_set()
            else "completed"
            if len(row["results"]) == len(row["steps"])
            and all(item["status"] in {"finished", "completed"} for item in row["results"])
            else "failed"
        )
    except Exception as exc:
        row.update(status="failed", error=type(exc).__name__)
    finally:
        watcher_stop.set()
        watcher.join()
        row["active"] = None
        _write(target, row)
        task.close()


def start(version):
    recipe = open_recipe(version)
    identifier = uuid4().hex
    task = TaskEvent(KIND, identifier, limit=settings()["limits"]["max_active_runs"])
    directory = _folder(identifier)
    try:
        directory.mkdir(parents=True)
        row = {**recipe, "version": version, "status": "running", "results": [], "active": None}
        _write(directory / "run.json", row)
        threading.Thread(target=_execute, args=(identifier, row, task), daemon=True, name=KIND).start()
    except Exception:
        task.close()
        raise
    return identifier


def status(identifier):
    row = _read(identifier, "run.json")
    if row["status"] == "running" and not lease_alive(KIND, identifier):
        row.update(status="interrupted", active=None)
    return row


def cancel(identifier):
    cancel_lease(KIND, UUID(str(identifier)).hex)
