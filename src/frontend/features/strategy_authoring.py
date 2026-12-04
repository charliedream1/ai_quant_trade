"""Shared authoring panel for the strategy canvas and strategy library."""

from inspect import signature
from typing import Any
from uuid import uuid4

import gradio as gr

from src.strategy.authoring import settings
from src.strategy.authoring_jobs import ACTIVE, StrategyAuthoringJobs

PRIVATE_EVENT: dict[str, Any] = (
    {"api_visibility": "private"} if "api_visibility" in signature(gr.Button.click).parameters else {"api_name": False}
)


def _account(request: gr.Request) -> str:
    return request.username or ""


def _detail(history: dict, identifier: str, request: gr.Request) -> dict[str, Any]:
    if not isinstance(history, dict) or not valid_history(history) or identifier not in history["runs"]:
        raise gr.Error(settings()["messages"]["missing"])
    try:
        return StrategyAuthoringJobs().detail(identifier, history["owner"], _account(request))
    except ValueError as exc:
        raise gr.Error(str(exc)) from None


def valid_history(state: dict) -> bool:
    return isinstance(state.get("owner"), str) and isinstance(state.get("runs"), list)


def render_authoring(default: str, prefix: str, apply=None, apply_inputs=(), apply_outputs=()):
    cfg = settings()
    examples = cfg["examples"]
    history = gr.BrowserState(storage_key=f"aiquant-{prefix}", secret=StrategyAuthoringJobs().browser_state_key())
    selected = gr.Dropdown([], label="生成记录", interactive=True, elem_id=f"{prefix}-history")
    with gr.Row():
        output = gr.Dropdown(
            [("图形策略", "graph"), ("Python 源码", "python")],
            value=default,
            label="产物格式",
            elem_id=f"{prefix}-format",
        )
        example = gr.Dropdown([entry["label"] for entry in examples], label="需求示例")
    requirement = gr.Textbox(
        label="策略需求", lines=4, max_length=cfg["limits"]["requirement_chars"], elem_id=f"{prefix}-requirement"
    )
    with gr.Row():
        submit = gr.Button("用 WorkBuddy 写策略", variant="primary", elem_id=f"{prefix}-submit")
        stop = gr.Button("停止生成", interactive=False, elem_id=f"{prefix}-cancel")
    progress = gr.Textbox(label="生成进度", lines=3, interactive=False, elem_id=f"{prefix}-progress")
    summary = gr.Textbox(label="生成说明", lines=2, interactive=False, visible=False)
    artifact = gr.Textbox(
        label="策略预览", lines=10, max_lines=20, interactive=False, visible=False, elem_id=f"{prefix}-artifact"
    )
    filename = gr.Textbox(visible=False)
    with gr.Row():
        apply_button = gr.Button("载入画布", visible=False, elem_id=f"{prefix}-apply")
        download = gr.Button("下载策略", visible=False, elem_id=f"{prefix}-download")
    timer = gr.Timer(cfg["limits"]["poll_seconds"], active=False)
    progress_outputs = [progress, summary, artifact, filename, apply_button, download, timer, stop]

    def render_status(row: dict):
        status = row["status"]
        events = [f"{item['time']}  {cfg['stages'][item['stage']]}" for item in row["events"]]
        if status == "interrupted":
            events.append(cfg["stages"][status])
        if row.get("error"):
            events.append(row["error"])
        if row.get("model"):
            events.append(row["model"])
        complete, active = status == "completed", status in ACTIVE
        return (
            "\n".join(events),
            gr.update(value=row.get("summary", ""), visible=bool(row.get("summary"))),
            gr.update(value=row.get("artifact", ""), visible=complete),
            cfg["formats"][row["output"]] if complete else "",
            gr.update(visible=bool(apply) and complete and row["output"] == "graph"),
            gr.update(visible=complete),
            gr.update(active=active),
            gr.update(interactive=active),
        )

    def open_job(state, identifier, request: gr.Request):
        if not identifier:
            return tuple(gr.skip() for _ in progress_outputs)
        return render_status(_detail(state, identifier, request))

    def choices(state, request: gr.Request):
        if not isinstance(state, dict) or not valid_history(state):
            return gr.update(choices=[], value=None)
        jobs = []
        for identifier in state.get("runs", [])[: cfg["limits"]["history"]]:
            try:
                row = StrategyAuthoringJobs().detail(identifier, state["owner"], _account(request))
            except (ValueError, KeyError):
                continue
            jobs.append(
                (f"{row['events'][0]['time']} · {cfg['formats'][row['output']]} · {identifier[:8]}", identifier)
            )
        return gr.update(choices=jobs, value=jobs[0][1] if jobs else None)

    def begin(text, kind, state, request: gr.Request):
        if not isinstance(state, dict) or not valid_history(state):
            state = {"owner": uuid4().hex, "runs": []}
        jobs = StrategyAuthoringJobs()
        try:
            if state["runs"]:
                try:
                    recent = jobs.detail(state["runs"][0], state["owner"], _account(request))
                except ValueError:
                    state = {"owner": uuid4().hex, "runs": []}
                else:
                    if recent["status"] in ACTIVE:
                        raise gr.Error(cfg["messages"]["active"])
            row = jobs.start(text, kind, state["owner"], _account(request))
        except ValueError as exc:
            raise gr.Error(str(exc)) from None
        state = {**state, "runs": [row["run_id"], *state["runs"][: cfg["limits"]["history"] - 1]]}
        return state, choices(state, request), *open_job(state, row["run_id"], request)

    def cancel(state, identifier, request: gr.Request):
        _detail(state, identifier, request)
        StrategyAuthoringJobs().cancel(identifier, state["owner"], _account(request))

    example.input(
        lambda label: next((entry["requirement"] for entry in examples if entry["label"] == label), ""),
        inputs=example,
        outputs=requirement,
        queue=False,
        **PRIVATE_EVENT,
    )
    submit.click(
        begin,
        [requirement, output, history],
        [history, selected, *progress_outputs],
        queue=False,
        **PRIVATE_EVENT,
    )
    history.change(choices, history, selected, queue=False, **PRIVATE_EVENT).then(
        open_job,
        [history, selected],
        progress_outputs,
        queue=False,
        **PRIVATE_EVENT,
    )
    selected.input(open_job, [history, selected], progress_outputs, queue=False, **PRIVATE_EVENT)
    timer.tick(open_job, [history, selected], progress_outputs, queue=False, **PRIVATE_EVENT)
    stop.click(cancel, [history, selected], queue=False, **PRIVATE_EVENT)
    download.click(
        None,
        [artifact, filename],
        queue=False,
        js="""(text, name) => {
            if (!text || !name) return;
            const link = document.createElement("a");
            const url = URL.createObjectURL(new Blob([text], {type: "text/plain;charset=utf-8"}));
            link.href = url;
            link.download = name;
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
        }""",
    )
    if apply:

        def apply_result(state, identifier, request: gr.Request, *inputs):
            row = _detail(state, identifier, request)
            if row["status"] != "completed" or row["output"] != "graph":
                raise gr.Error(cfg["messages"]["graph"])
            return apply(row, *inputs)

        apply_button.click(
            apply_result,
            [history, selected, *apply_inputs],
            list(apply_outputs),
            queue=False,
            **PRIVATE_EVENT,
        )
