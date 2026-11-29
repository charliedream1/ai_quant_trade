"""Reusable paged pool picker for the backtest entry points."""

from dataclasses import dataclass
from typing import Any

import gradio as gr

from src.engine.backtest.pools import (
    WORKFLOW_POOL_SOURCE,
    freeze_pool,
    load_candidates,
    pool_catalog,
    pool_settings,
    screen_candidates,
)
from src.frontend.common.callbacks import safe


@dataclass
class PoolDraft:
    candidate: dict
    checked: list[str]
    scores: dict
    rule: dict | None = None

    def page(self, query, number, size):
        needle = (query or "").strip().casefold()
        matched = [(symbol, name) for symbol, name in self.candidate["rows"] if needle in f"{symbol} {name}".casefold()]
        total = max(1, (len(matched) + size - 1) // size)
        number = min(total, max(1, int(number or 1)))
        page = matched[(number - 1) * size : number * size]
        choices = []
        for symbol, name in page:
            label = symbol if name == symbol else f"{name} · {symbol}"
            if symbol in self.scores:
                label += f" · {self.scores[symbol]:.4g}"
            choices.append((label, symbol))
        selected = set(self.checked)
        coverage = f"第 {number}/{total} 页 · 已勾选 {len(selected)} / {len(self.candidate['rows'])} 只"
        if self.rule:
            coverage += f" · {self.rule['eligible_count']} 只通过筛选条件"
        return (
            gr.update(choices=choices, value=[symbol for symbol, _ in page if symbol in selected]),
            number,
            coverage,
            [symbol for symbol, _ in page],
        )


def render_pool_picker(
    context_inputs,
    get_context,
    *,
    catalog=pool_catalog,
    load=load_candidates,
    screen=screen_candidates,
    title="回测股票池",
    native=False,
):
    settings = pool_settings()
    draft = gr.State(None)
    visible_codes = gr.State([])
    frozen = gr.State(None)
    with gr.Accordion(title, open=False) as panel:
        with gr.Row():
            source = gr.Dropdown([], label="候选池来源", interactive=True)
            refresh = gr.Button("刷新来源", scale=0)
            load_button = gr.Button("加载名单", scale=0)
        allow_current = gr.Checkbox(label="使用当前指数成分回看历史", value=False, visible=not native)
        with gr.Row():
            search = gr.Textbox(label="搜索代码或名称", interactive=True)
            page = gr.Number(value=1, precision=0, minimum=1, label="页码", scale=0)
        rows = gr.CheckboxGroup([], label="候选证券", interactive=True, elem_classes=["no-i18n"])
        summary = gr.Markdown()
        with gr.Row():
            select_page = gr.Button("勾选本页", interactive=False)
            select_all = gr.Button("勾选全池", interactive=False)
            clear_all = gr.Button("清空勾选", interactive=False)
        with gr.Accordion("按规则自动选股", open=False):
            with gr.Row():
                rule = gr.Dropdown(
                    [(label, key) for key, label in settings["rules"].items()],
                    label="筛选规则",
                    value="momentum",
                    interactive=True,
                )
                window = gr.Number(value=settings["window"], label="观察交易日", precision=0, interactive=True)
                top_n = gr.Number(value=settings["top_n"], label="保留数量", precision=0, interactive=True)
            screen_button = gr.Button("生成候选名单", interactive=False)
        with gr.Row():
            apply = gr.Button("应用股票池", variant="primary", interactive=False)
            reset = gr.Button("清除已应用的股票池")
        status = gr.Markdown(elem_classes=["no-i18n"])

    page_outputs = [rows, page, summary, visible_codes]
    draft_actions = [select_page, select_all, clear_all, screen_button, apply]

    def sources(*values):
        context = get_context(*values)
        choices = catalog(context["market"]) if not native else catalog(context)
        return gr.update(choices=choices, value=choices[0][1] if choices else None)

    for event in (panel.expand, refresh.click):
        event(safe(sources), context_inputs, source, queue=False)

    def load_rows(source_id, current, *values):
        context = get_context(*values)
        if not source_id:
            raise ValueError("请先选择候选池来源")
        if native:
            candidate = load(context, source_id)
        else:
            candidate = load(context["market"], source_id, context["before"], current)
        checked = [symbol for symbol, _ in candidate["rows"]] if source_id == WORKFLOW_POOL_SOURCE else []
        loaded = PoolDraft(candidate, checked, {})
        return (
            loaded,
            "",
            *loaded.page("", 1, settings["page_size"]),
            *(gr.update(interactive=True) for _ in draft_actions),
        )

    load_button.click(
        safe(load_rows, cancel_outputs=6 + len(draft_actions)),
        [source, allow_current, *context_inputs],
        [draft, search, *page_outputs, *draft_actions],
    )

    def view(value, query, number):
        if value is None:
            return gr.update(choices=[], value=[]), 1, "", []
        return value.page(query, number, settings["page_size"])

    search.input(safe(lambda value, query: view(value, query, 1)), [draft, search], page_outputs, queue=False)
    page.input(safe(view), [draft, search, page], page_outputs, queue=False)

    def check(value, page_codes, marked):
        if value is None:
            return value, ""
        selected = set(value.checked) - set(page_codes) | set(marked)
        value.checked = [symbol for symbol, _ in value.candidate["rows"] if symbol in selected]
        return value, f"已勾选 {len(value.checked)} / {len(value.candidate['rows'])} 只"

    rows.input(safe(check), [draft, visible_codes, rows], [draft, summary], queue=False)

    def bulk(value, query, number, page_codes, scope):
        if value is not None:
            marked = set(value.checked)
            if scope == "all":
                marked = set(dict(value.candidate["rows"]))
            elif scope == "page":
                marked.update(page_codes)
            else:
                marked.clear()
            value.checked = [symbol for symbol, _ in value.candidate["rows"] if symbol in marked]
        return value, *view(value, query, number)

    for action, scope in ((select_page, "page"), (select_all, "all"), (clear_all, "none")):

        def update_bulk(value, query, number, codes, scope=scope):
            return bulk(value, query, number, codes, scope)

        action.click(safe(update_bulk), [draft, search, page, visible_codes], [draft, *page_outputs], queue=False)

    progress_tracker = gr.Progress()

    def rank(value, source_id, method, length, count, *values, progress=progress_tracker):
        context = get_context(*values)
        _check_context(value, context, source_id)
        kwargs: dict[str, Any] = {"snapshot_id": context.get("snapshot_id"), "progress": progress}
        if native:
            kwargs["history_loader"] = lambda *args: screen(context, *args)
        selected, scores, evidence = screen_candidates(
            value.candidate, context["before"], method, int(length or 0), int(count or 0), **kwargs
        )
        value.checked, value.scores, value.rule = selected, scores, evidence
        value.candidate["before"] = context["before"]
        order = {symbol: index for index, symbol in enumerate(scores)}
        value.candidate["rows"].sort(key=lambda row: (order.get(row[0], len(order)), row[0]))
        return value, "", *view(value, "", 1)

    screen_event = screen_button.click(
        safe(rank), [draft, source, rule, window, top_n, *context_inputs], [draft, search, *page_outputs]
    )

    def freeze(value, source_id, *values):
        context = get_context(*values)
        _check_context(value, context, source_id)
        latest = value.candidate["evidence"].get("membership_as_of")
        locked_date = value.candidate["before"] if latest or value.rule else None
        if locked_date and context["before"] != locked_date:
            raise ValueError("开始日期已变化，请重新加载或筛选股票池")
        snapshot = freeze_pool(value.candidate, value.checked, locked_date, value.rule)
        codes = ", ".join(snapshot["symbols"])
        return snapshot, f"已应用 {len(value.checked)} 只 · {codes}"

    apply.click(safe(freeze), [draft, source, *context_inputs], [frozen, status], queue=False)
    reset.click(lambda: (None, "已清除本次股票池"), outputs=[frozen, status], cancels=[screen_event], queue=False)
    return frozen


def _check_context(value, context, source_id):
    if value is None:
        raise ValueError("请先加载候选名单")
    if value.candidate["source"] != source_id:
        raise ValueError("候选池来源已变化，请重新加载名单")
    if value.candidate["market"] != context["market"]:
        raise ValueError("市场已变化，请重新加载名单")
    for key in ("dataset_id", "native_pool", "training_id"):
        if key in value.candidate["evidence"] and value.candidate["evidence"][key] != context.get(key):
            raise ValueError("实验范围已变化，请重新加载名单")
