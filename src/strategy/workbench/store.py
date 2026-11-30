"""Store experiment revisions and references to existing engine jobs."""

import json

from src.core.exceptions import BusinessError, ErrorCode
from src.core.repository import Repository, json_loads
from src.core.timeutil import utc_now_iso

from .configuration import Configuration

EXPERIMENTS = "strategy_workbench_experiments"
REVISIONS = "strategy_workbench_revisions"
STEPS = "strategy_workbench_steps"


class WorkbenchStore:
    def __init__(self, repo=None):
        self.repo = repo or Repository()

    def revision(self, experiment, revision=None):
        row = self.repo.get(EXPERIMENTS, experiment)
        selected = revision or row["revision"]
        record = self.repo.db.query_one(
            f"SELECT configuration FROM {REVISIONS} WHERE experiment_id=? AND revision=?", (experiment, selected)
        )
        if record is None:
            raise BusinessError(ErrorCode.NOT_FOUND, "Experiment revision does not exist.")
        configuration = json_loads(record["configuration"])
        strategy_version = configuration.pop("_strategy_version", {})
        return {**row, "revision": selected, "configuration": configuration, "strategy_version": strategy_version}

    def save(self, name, configuration, strategy_version, experiment=None, expected_revision=None):
        config = Configuration.model_validate(configuration).model_dump(mode="json")
        name = str(name).strip()
        if not name or len(name) > 120:
            raise ValueError("Enter an experiment name of up to 120 characters.")
        now = utc_now_iso()
        with self.repo.db.transaction(immediate=True):
            if experiment is None:
                experiment = self.repo.insert(EXPERIMENTS, {"name": name, "updated_at": now})["id"]
                revision = 1
            else:
                current = self.revision(experiment)
                if current["revision"] != expected_revision:
                    raise BusinessError(
                        ErrorCode.CONSTRAINT_CONFLICT, "The experiment changed. Reopen it before saving."
                    )
                if (
                    config == current["configuration"]
                    and name == current["name"]
                    and strategy_version == current["strategy_version"]
                ):
                    return current
                revision = current["revision"] + 1
                self.repo.update(EXPERIMENTS, experiment, {"name": name, "revision": revision, "updated_at": now})
            self.repo.db.execute(
                f"INSERT INTO {REVISIONS}(experiment_id,revision,configuration,created_at) VALUES(?,?,?,?)",
                (
                    experiment,
                    revision,
                    json.dumps({**config, "_strategy_version": strategy_version}, ensure_ascii=False),
                    now,
                ),
            )
        return self.revision(experiment, revision)

    @staticmethod
    def decode(row):
        return {**row, "artifact": json_loads(row["artifact"], {})} if row else None

    def latest(self, experiment, kind, key):
        return self.decode(
            self.repo.db.query_one(
                f"SELECT * FROM {STEPS} WHERE experiment_id=? AND kind=? AND input_key=? ORDER BY id DESC LIMIT 1",
                (experiment, kind, key),
            )
        )

    def create_step(self, experiment, revision, kind, key, status, artifact):
        now = utc_now_iso()
        return self.decode(
            self.repo.insert(
                STEPS,
                {
                    "experiment_id": experiment,
                    "revision": revision,
                    "kind": kind,
                    "input_key": key,
                    "status": status,
                    "artifact": artifact,
                    "created_at": now,
                    "updated_at": now,
                },
            )
        )

    def steps(self, experiment):
        self.repo.get(EXPERIMENTS, experiment)
        return [self.decode(row) for row in self.repo.list(STEPS, "experiment_id=?", (experiment,), limit=100)]

    def step(self, experiment, step_id):
        row = self.repo.get(STEPS, step_id)
        if row["experiment_id"] != experiment:
            raise BusinessError(ErrorCode.NOT_FOUND, "Experiment step does not exist.")
        return self.decode(row)
