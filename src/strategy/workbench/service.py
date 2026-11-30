"""Coordinate prerequisites and existing engine runs for an experiment revision."""

from threading import RLock, Thread, current_thread
from typing import Any

from src.core.exceptions import BusinessError, ErrorCode
from src.core.logger import get_logger
from src.core.repository import json_loads
from src.core.task_control import TaskEvent, cancel_lease, lease_alive
from src.core.timeutil import utc_now_iso
from src.engine.backtest.comparison import compare_saved_runs
from src.engine.backtest.config import backtest_config
from src.engine.backtest.saved_runs import load_saved_run

from . import adapters
from .configuration import Configuration, identity
from .store import EXPERIMENTS, STEPS, WorkbenchStore

ACTIVE = {"queued", "running"}
COMPARISONS = "strategy_workbench_comparisons"
LOG = get_logger("strategy.workbench")
WORKERS: dict[Thread, TaskEvent] = {}
WORKER_LOCK = RLock()


def _lease_kind(step):
    return "workbench_data" if step["kind"] == "data" else "workbench_dispatch"


def shutdown():
    with WORKER_LOCK:
        busy = list(WORKERS.items())
    for _, lease in busy:
        lease.set()
    for worker, _ in busy:
        worker.join()


class Workbench:
    def __init__(self, store=None):
        self.store = store or WorkbenchStore()
        self.repo = self.store.repo

    def experiments(self):
        return self.repo.list(EXPERIMENTS, order_by="updated_at DESC, id DESC", limit=100)

    def save(self, name, configuration, experiment=None, revision=None):
        config = Configuration.model_validate(configuration)
        return self.store.save(name, config, adapters.strategy_identity(config), experiment, revision)

    def _refresh(self, step):
        if not step or step["status"] not in ACTIVE:
            return step
        progress = None
        if run := step["artifact"].get("run_id"):
            try:
                status, progress = adapters.run_status(step["artifact"])
            except BusinessError as exc:
                if exc.code != ErrorCode.NOT_FOUND:
                    raise
                status = "interrupted"
                step["error"] = "The linked engine record is unavailable."
        elif lease_alive(_lease_kind(step), step["id"], self.repo):
            status = "running"
        else:
            status = "interrupted"
            step["error"] = "The worker stopped. Retry this step."
        if status != step["status"]:
            step = self.store.decode(
                self.repo.update(
                    STEPS, step["id"], {"status": status, "error": step["error"], "updated_at": utc_now_iso()}
                )
            )
        return {**step, "progress": progress} if run else step

    def _latest(self, experiment, kind, key):
        return self._refresh(self.store.latest(experiment, kind, key))

    def _dependencies(self, experiment, config, strategy_version):
        needed = adapters.needs_training(config)
        data = self._latest(experiment, "data", config.data_key())
        keys = {"data": config.data_key()}
        steps = {"data": data, "training": None, "backtest": None}
        if data and data["status"] == "finished":
            data_identity = identity(data["artifact"])
            if needed:
                keys["training"] = identity(
                    [data_identity, strategy_version.get("signal"), config.signal, config.periods]
                )
                steps["training"] = self._latest(experiment, "training", keys["training"])
            model = steps["training"]
            if not needed or model and model["status"] == "finished":
                keys["backtest"] = identity(
                    [data_identity, strategy_version, model["id"] if model else None, config.model_dump(mode="json")]
                )
                steps["backtest"] = self._latest(experiment, "backtest", keys["backtest"])
        return needed, steps, keys

    def detail(self, experiment):
        with self.repo.db.transaction(immediate=True):
            revision = self.store.revision(experiment)
            config = Configuration.model_validate(revision["configuration"])
            needed, steps, keys = self._dependencies(experiment, config, revision["strategy_version"])
            history = [self._refresh(step) for step in self.store.steps(experiment)]
        return {**revision, "requires_training": needed, "steps": steps, "available": list(keys), "history": history}

    def start(self, experiment: int, revision: int, kind: str, refresh_data: bool = False):
        if kind not in {"data", "training", "backtest"}:
            raise ValueError("Unknown workbench step.")
        with self.repo.db.transaction(immediate=True):
            draft = self.store.revision(experiment)
            if draft["revision"] != revision:
                raise BusinessError(ErrorCode.CONSTRAINT_CONFLICT, "Reopen the latest experiment revision.")
            config = Configuration.model_validate(draft["configuration"])
            if kind != "data" and adapters.strategy_identity(config) != draft["strategy_version"]:
                raise BusinessError(ErrorCode.CONSTRAINT_CONFLICT, "The strategy changed. Save a new revision.")
            _, steps, keys = self._dependencies(experiment, config, draft["strategy_version"])
            if kind not in keys:
                raise BusinessError(ErrorCode.TASK_NOT_FINISHED, "Complete the prerequisite steps first.")
            previous = steps[kind]
            if previous and (
                previous["status"] in ACTIVE
                or previous["status"] == "finished"
                and kind != "backtest"
                and not (kind == "data" and refresh_data)
            ):
                return previous
            step = self.store.create_step(experiment, revision, kind, keys[kind], "queued", {})
            try:
                lease = TaskEvent(_lease_kind(step), step["id"], self.repo, backtest_config()["execution"]["workers"])
            except ValueError as exc:
                raise BusinessError(ErrorCode.CONSTRAINT_CONFLICT, str(exc)) from exc
        worker = Thread(
            target=self._execute,
            args=(step, config, steps, draft["strategy_version"], lease),
            name="strategy-workbench",
            daemon=True,
        )
        try:
            with WORKER_LOCK:
                WORKERS[worker] = lease
                worker.start()
        except Exception:
            with WORKER_LOCK:
                WORKERS.pop(worker, None)
            self._finish(step, "failed", "Could not start the workbench worker.")
            lease.close()
            raise
        return step

    def _finish(self, step, status, error="", artifact=None):
        self.repo.update(
            STEPS,
            step["id"],
            {
                "status": status,
                "error": error,
                "updated_at": utc_now_iso(),
                "artifact": artifact or {},
            },
        )

    @staticmethod
    def _error_text(exc):
        if isinstance(exc, (ValueError, BusinessError)):
            from src.core.redaction import redact_text

            return redact_text(str(exc))
        return "The engine could not complete this step."

    def _execute(self, step, config, steps, strategy_version, lease):
        def checkpoint():
            if lease.is_set():
                raise InterruptedError("Cancelled at a workbench checkpoint.")

        def emit(phase, label, data):
            if phase == "data" and data.get("status") == "completed":
                self.repo.update(STEPS, step["id"], {"artifact": {"last_symbol": label}, "updated_at": utc_now_iso()})

        try:
            checkpoint()
            kind = step["kind"]
            LOG.info(
                "Experiment step started | experiment={} revision={} step={} kind={}",
                step["experiment_id"],
                step["revision"],
                step["id"],
                kind,
            )
            if kind == "data":
                artifact = adapters.prepare(config, emit, checkpoint)
                checkpoint()
                self._finish(step, "finished", artifact=artifact)
            else:
                if adapters.strategy_identity(config) != strategy_version:
                    raise ValueError("The strategy changed. Save a new revision.")
                data = steps["data"]["artifact"]
                model = steps["training"]["artifact"] if steps["training"] else None
                artifact = (
                    adapters.launch_training(config, data)
                    if kind == "training"
                    else adapters.launch_backtest(config, data, model)
                )
                self._finish(step, "running", artifact=artifact)
                if lease.is_set():
                    adapters.cancel_run(artifact)
        except InterruptedError:
            self._finish(step, "cancelled", "The step was cancelled.")
        except Exception as exc:
            LOG.warning("Experiment step failed | step={} error_type={}", step["id"], type(exc).__name__)
            # Keep local paths and provider credentials out of the persisted user-facing error.
            self._finish(step, "failed", self._error_text(exc))
        finally:
            lease.close()
            with WORKER_LOCK:
                WORKERS.pop(current_thread(), None)

    def cancel(self, experiment, step_id):
        step = self._refresh(self.store.step(experiment, step_id))
        if step["status"] in ACTIVE:
            if step["artifact"].get("run_id"):
                adapters.cancel_run(step["artifact"])
            else:
                cancel_lease(_lease_kind(step), step["id"], self.repo)
        return step

    def result_key(self, experiment, step_id):
        step = self._refresh(self.store.step(experiment, step_id))
        if step["kind"] != "backtest" or step["status"] != "finished":
            raise BusinessError(ErrorCode.TASK_NOT_FINISHED, "Select a completed backtest.")
        ref = step["artifact"]
        return f"{ref['engine']}:{ref['run_id']}"

    def result(self, experiment, step_id):
        return load_saved_run(self.result_key(experiment, step_id))

    def compare(self, experiment, step_ids, benchmark=""):
        step_ids = list(dict.fromkeys(step_ids))
        keys = [self.result_key(experiment, step) for step in step_ids]
        if not keys:
            raise ValueError("Select at least one completed backtest.")
        steps = [self.store.step(experiment, step_id) for step_id in step_ids]
        revisions = [self.store.revision(experiment, step["revision"]) for step in steps]
        baseline = revisions[0]["configuration"]
        result = compare_saved_runs(keys, baseline["market"], benchmark)
        changes: list[list[Any]] = []
        for index, (run, step, revision) in enumerate(zip(result["runs"], steps, revisions, strict=True)):
            label = f"v{revision['revision']} · #{step['id']}"
            run["workbench_label"] = ("基线 " if index == 0 else "") + label
            changes.extend(
                [label, field, baseline_value, revision["configuration"].get(field)]
                for field, baseline_value in baseline.items()
                if baseline_value != revision["configuration"].get(field)
            )
        return {**result, "configuration_changes": changes}

    def comparisons(self, experiment):
        self.repo.get(EXPERIMENTS, experiment)
        return self.repo.list(COMPARISONS, "experiment_id=?", (experiment,), limit=100)

    def save_comparison(self, experiment, step_ids, benchmark):
        result = self.compare(experiment, step_ids, benchmark)
        row = self.repo.insert(
            COMPARISONS,
            {
                "experiment_id": experiment,
                "baseline_step": step_ids[0],
                "selected_steps": step_ids,
                "benchmark": benchmark,
                "created_at": utc_now_iso(),
            },
        )
        return row["id"], result

    def open_comparison(self, experiment, comparison):
        row = self.repo.get(COMPARISONS, comparison)
        if row["experiment_id"] != experiment:
            raise BusinessError(ErrorCode.NOT_FOUND, "Comparison does not belong to this experiment.")
        return self.compare(experiment, json_loads(row["selected_steps"]), row["benchmark"])
