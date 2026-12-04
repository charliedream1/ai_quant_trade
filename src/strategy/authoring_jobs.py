"""Own private authoring jobs independently of the browser poller."""

from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from threading import RLock, Thread
from time import monotonic
from typing import Any
from uuid import UUID, uuid4

from filelock import FileLock

from src.core.logger import get_logger
from src.core.task_control import TaskEvent, cancel_lease, lease_alive
from src.core.timeutil import utc_now_iso
from src.engine.market.model_graph.store import GraphStore

from .authoring import generate, settings, validate_response

KIND = "strategy_authoring"
ACTIVE = {"queued", "generating", "validating"}


@dataclass
class Job:
    stop: TaskEvent
    thread: Thread


_LOCK = RLock()
_JOBS: dict[str, Job] = {}


def _owner_hash(owner: str, account: str) -> str:
    if not isinstance(owner, str) or len(owner) != 32 or UUID(owner).hex != owner:
        raise ValueError(settings()["messages"]["missing"])
    return sha256(f"{account}:{owner}".encode()).hexdigest()


class StrategyAuthoringJobs:
    def __init__(self) -> None:
        self.cfg = settings()
        self.store = GraphStore(self.cfg["storage"])

    def browser_state_key(self) -> str:
        path = self.store.root / ".browser-state"
        with FileLock(str(path) + ".lock"):
            if not path.exists():
                path.write_text(uuid4().hex, encoding="ascii")
            return path.read_text(encoding="ascii")

    def start(self, requirement: str, output: str, owner: str, account: str = "") -> dict[str, Any]:
        owner_hash = _owner_hash(owner, account)
        requirement = (requirement or "").strip()
        limits = self.cfg["limits"]
        if not requirement or len(requirement) > limits["requirement_chars"]:
            raise ValueError(self.cfg["messages"]["requirement"])
        if output not in self.cfg["formats"]:
            raise ValueError(self.cfg["messages"]["format"])
        identifier = uuid4().hex
        lease = TaskEvent(KIND, identifier, limit=limits["active_jobs"])
        row: dict[str, Any] = {"run_id": identifier, "owner": owner_hash, "output": output, "events": []}
        try:
            self._stage(row, "queued")
            thread = Thread(target=self._execute, args=(row, requirement, lease), name=KIND, daemon=True)
            with _LOCK:
                _JOBS[identifier] = Job(lease, thread)
                thread.start()
        except BaseException:
            with _LOCK:
                _JOBS.pop(identifier, None)
            lease.close()
            raise
        return {"run_id": identifier}

    def _stage(self, row: dict[str, Any], stage: str) -> None:
        row["status"] = stage
        row["events"].append({"stage": stage, "time": utc_now_iso()})
        self.store.save(row)
        get_logger(KIND).info("Strategy authoring | job={} stage={}", row["run_id"], stage)

    def _execute(self, row: dict[str, Any], requirement: str, lease: TaskEvent) -> None:
        identifier = row["run_id"]
        try:
            if lease.is_set():
                raise InterruptedError
            self._stage(row, "generating")
            completion = generate(requirement, row["output"], self.store.directory(identifier), lease.is_set)
            if lease.is_set():
                raise InterruptedError
            self._stage(row, "validating")
            result = validate_response(completion["text"], row["output"])
            if lease.is_set():
                raise InterruptedError
            row.update({key: completion[key] for key in ("model", "usage", "duration_ms")})
            row.update(result)
            self._stage(row, result["status"])
        except Exception as exc:
            if lease.is_set() or isinstance(exc, InterruptedError):
                self._stage(row, "cancelled")
            else:
                allowed = self.cfg["messages"].values()
                row["error"] = str(exc) if str(exc) in allowed else self.cfg["messages"]["unavailable"]
                self._stage(row, "failed")
                get_logger(KIND).warning("Strategy authoring failed | job={} type={}", identifier, type(exc).__name__)
        finally:
            lease.close()
            with _LOCK:
                _JOBS.pop(identifier, None)

    def detail(self, identifier: str, owner: str, account: str = "") -> dict[str, Any]:
        owner_hash = _owner_hash(owner, account)
        try:
            if UUID(identifier).hex != identifier or not (self.store.root / identifier / "run.json").is_file():
                raise ValueError
            row = self.store.get(identifier)
        except (AttributeError, TypeError, ValueError, OSError):
            raise ValueError(self.cfg["messages"]["missing"]) from None
        if not compare_digest(row.pop("owner", ""), owner_hash):
            raise ValueError(self.cfg["messages"]["missing"])
        if row["status"] in ACTIVE and not lease_alive(KIND, identifier):
            row = self.store.get(identifier)
            row.pop("owner")
            if row["status"] in ACTIVE:
                row["status"] = "interrupted"
        return row

    def cancel(self, identifier: str, owner: str, account: str = "") -> None:
        if self.detail(identifier, owner, account)["status"] in ACTIVE:
            cancel_lease(KIND, identifier)


def shutdown() -> None:
    with _LOCK:
        jobs = list(_JOBS.values())
    for job in jobs:
        job.stop.set()
    deadline = monotonic() + settings()["limits"]["shutdown_seconds"]
    for job in jobs:
        job.thread.join(max(0, deadline - monotonic()))
