"""Edit, save, and execute versioned research recipes from the workbench."""

import json
from html import escape

import gradio as gr

from src.agent.skill_runner import workbench
from src.agent.skill_runner.catalog import settings

from ..common.callbacks import safe


def render_workflow_editor():
    config = settings()
    recipes = config["workflows"]
    with gr.Row():
        title = gr.Textbox(label="工作流名称")
        template = gr.Dropdown([(row["label"], key) for key, row in recipes.items()], label="添加研究步骤")
        add = gr.Button("添加步骤")
    steps = gr.Code(value="[]", language="json", label="执行顺序与步骤参数", lines=9)
    with gr.Row():
        position = gr.Number(value=1, precision=0, minimum=1, label="要调整的步骤序号")
        earlier = gr.Button("上移步骤")
        later = gr.Button("下移步骤")
        preview = gr.Button("校验步骤")
    gr.Markdown("步骤按从上到下的顺序执行。填写必需参数后保存，再选择版本运行。")
    with gr.Row():
        versions = gr.Dropdown(workbench.catalog("recipe.json"), label="已保存版本", interactive=True)
        save = gr.Button("保存新版本", variant="primary")
        reload = gr.Button("打开版本")
        run = gr.Button("运行选定版本")
    with gr.Row():
        runs = gr.Dropdown(workbench.catalog("run.json"), label="运行历史", interactive=True)
        refresh = gr.Button("刷新历史")
        cancel = gr.Button("取消运行")
    status = gr.Markdown()
    details = gr.HTML()
    timer = gr.Timer(config["limits"]["workbench_poll_seconds"], active=False)

    def append(key, source):
        if key not in recipes:
            raise ValueError("请先选择研究步骤")
        items = json.loads(source or "[]")
        items.append(
            {
                "skill": key,
                "request": dict.fromkeys(recipes[key]["required"], ""),
                "provider": {"backend": "qoder" if recipes[key]["family"] == "relation_graph" else "api"},
            }
        )
        return json.dumps(items, ensure_ascii=False, indent=2)

    def save_recipe(name, source):
        key = workbench.save(name, json.loads(source))
        return gr.update(choices=workbench.catalog("recipe.json"), value=key)

    def reorder(source, number, offset):
        items = json.loads(source or "[]")
        index = int(number or 1) - 1
        destination = index + offset
        if not (0 <= index < len(items) and 0 <= destination < len(items)):
            raise ValueError("选中的步骤无法继续移动")
        items[index], items[destination] = items[destination], items[index]
        return json.dumps(items, ensure_ascii=False, indent=2), destination + 1

    def validate(source):
        items = json.loads(source or "[]")
        workbench.validate(items)
        return f"{len(items)} 项步骤校验通过"

    def load_recipe(key):
        row = workbench.open_recipe(key)
        return row["title"], json.dumps(row["steps"], ensure_ascii=False, indent=2)

    def show(key):
        if not key:
            return "", "", gr.update(active=False)
        row = workbench.status(key)
        active = row["status"] == "running"
        records = [
            f"<li>{escape(item['skill'])} · {escape(item['status'])} "
            f'<a href="/api/v1/research-skills/runs/{item["run_id"]}/files/result.json" '
            f'target="_blank" rel="noopener">结果</a></li>'
            for item in row["results"]
        ]
        if active and row.get("active"):
            records.append(f"<li>正在执行第 {len(row['results']) + 1} 步</li>")
        return (
            f"**{row['status']}** · {len(row['results'])}/{len(row['steps'])}",
            "<ol>" + "".join(records) + "</ol>",
            gr.update(active=active),
        )

    def submit(key):
        identifier = workbench.start(key)
        return gr.update(choices=workbench.catalog("run.json"), value=identifier), *show(identifier)

    add.click(safe(append), inputs=[template, steps], outputs=steps)
    earlier.click(safe(lambda source, number: reorder(source, number, -1)), [steps, position], [steps, position])
    later.click(safe(lambda source, number: reorder(source, number, 1)), [steps, position], [steps, position])
    preview.click(safe(validate), inputs=steps, outputs=status)
    save.click(safe(save_recipe), inputs=[title, steps], outputs=versions)
    reload.click(safe(load_recipe), inputs=versions, outputs=[title, steps])
    run.click(safe(submit), inputs=versions, outputs=[runs, status, details, timer])
    refresh.click(lambda: gr.update(choices=workbench.catalog("run.json")), outputs=runs, queue=False)
    runs.input(safe(show), inputs=runs, outputs=[status, details, timer], queue=False)
    timer.tick(safe(show), inputs=runs, outputs=[status, details, timer], queue=False)
    cancel.click(safe(workbench.cancel), inputs=runs, queue=False)
