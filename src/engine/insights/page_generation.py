"""Current-observation commentary is distinct from strict historical research roles."""

import os

from src.agent.cli_catalog import require_free_workbuddy_model
from src.agent.providers.registry import require_native
from src.core.config import get_settings
from src.core.page_analysis_snapshot import analysis_config
from src.engine.market.model_graph.generation import complete_workbuddy, workbuddy_paths
from src.observability.instrumentation import traced
from src.observability.runtime import current_observation
from src.strategy.codex_cli import CodexCliRunner


def current_commentary(task, backend):
    from .research_workspace import guide_preset

    preset = guide_preset(task) or analysis_config()["presets"][task]
    return backend in {"codex", "workbuddy"} and preset["method"] != "experiment"


def workbuddy_capability(selection, messages):
    if get_settings().data_mode == "mock" and os.environ.get("ALL_IN_ONE_ENABLE_REAL_CLI", "").lower() not in {
        "1",
        "true",
        "yes",
    }:
        raise ValueError(messages["mock_cli_disabled"])
    workbuddy_paths()
    if selection.get("reasoning_effort"):
        raise ValueError("WorkBuddy commentary does not support a reasoning effort override.")
    model = selection.get("model_name") or require_free_workbuddy_model()
    selection["model_name"] = model
    return {
        "backend": "workbuddy",
        "model_name": model,
        "research_mode": "current_observation_commentary",
        "historical_validation": False,
    }


def capability(task, selection):
    if get_settings().data_mode == "mock" and os.environ.get("ALL_IN_ONE_ENABLE_REAL_CLI", "").lower() not in {
        "1",
        "true",
        "yes",
    }:
        from .config import insight_config

        raise ValueError(insight_config()["messages"]["mock_cli_disabled"])
    backend = selection["backend"]
    if backend == "workbuddy":
        ui = analysis_config()["ui"]
        if not current_commentary(task, backend):
            raise ValueError(ui["workbuddy_experiment"])
        from .config import insight_config

        return workbuddy_capability(selection, insight_config()["messages"])
    if not current_commentary(task, backend):
        return require_native(selection)
    state = require_native(selection, strict=False)
    state["research_mode"] = "current_observation_commentary"
    state["historical_validation"] = False
    return state


@traced("llm.page_commentary", "generation")
def commentary(prompt, payload, cfg, emit):
    from .store import InsightStore

    capability(payload["page_task"], payload)
    from .research_workspace_storage import JOB_STORAGE

    storage = JOB_STORAGE.get()
    directory = (
        storage.job_directory(payload["page_run_id"]) if storage else InsightStore().directory(payload["page_run_id"])
    )
    if payload["backend"] == "workbuddy":
        return workbuddy_commentary(prompt, payload, cfg, emit, directory, storage=bool(storage))
    runner = CodexCliRunner(
        project_root=directory,
        access_mode=payload.get("access_mode", "read-only"),
        temp_directory=directory if storage else None,
        timeout_seconds=cfg["defaults"]["read_timeout"],
    )
    text = []
    size = 0
    for event in runner.stream(
        prompt,
        model=payload.get("model_name", ""),
        reasoning_effort=payload.get("reasoning_effort", ""),
        stdin_prompt=True,
        cancelled=payload.get("_cancelled"),
    ):
        if event.kind in {"process", "turn", "message", "warning", "error"}:
            emit(event.kind, event.text)
        if event.kind == "error":
            raise ValueError(event.text)
        if event.kind == "message":
            size += len(event.text)
            if size > cfg["defaults"]["max_output_chars"]:
                raise ValueError("Page commentary exceeds response limit")
            text.append(event.text)
    if not text:
        raise ValueError("CLI returned no commentary")
    return "".join(text)


def workbuddy_commentary(prompt, payload, cfg, emit, directory, *, storage=False):
    ui = analysis_config()["ui"]
    emit("stage", ui["workbuddy_started"])

    def cli_event(phase):
        if phase == "running":
            emit("process", "WorkBuddy CLI is running")

    emit("process", "Starting WorkBuddy CLI")
    result = complete_workbuddy(
        prompt,
        model=payload["model_name"],
        directory=directory,
        cancelled=payload.get("_cancelled") or (lambda: False),
        system_prompt=cfg["prompts"]["system"],
        max_output_chars=cfg["defaults"]["max_output_chars"],
        cli_event=cli_event,
        visible_feedback=lambda text: emit("message", text),
        **({"temp_directory": directory} if storage else {}),
    )
    current_observation().finish(model=result["model"], usage=result["usage"])
    emit("process", "WorkBuddy CLI returned its response")
    emit(
        "usage",
        ui["workbuddy_finished"],
        {
            **{key: result[key] for key in ("model", "reported_cost", "duration_ms")},
            "tokens": result["usage"],
        },
    )
    return result["text"]
