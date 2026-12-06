"""On-demand macroeconomic and financial views with optional model research."""

import gradio as gr

from src.data import current_market
from src.engine.economics.config import economics_config
from src.frontend.service.financial_views import financial_disclosures, financial_section

from ..common.callbacks import safe
from ..common.components import plot, table
from ..common.data_sources import economic_sources, macro_guide, source_footer
from .page_analysis import page_report_button


def render_economics(service, kind, shared_symbol=None, *, show_report=True):
    cfg = economics_config()
    ui = cfg["ui"]
    if show_report and shared_symbol is None:
        page_report_button()
    gr.Markdown(ui["intro"])
    kind_state = gr.State(kind)
    with gr.Row():
        series = gr.Dropdown(
            [(row["label"], key) for key, row in cfg["macro"].items()],
            value=list(cfg["macro"]),
            multiselect=True,
            label=ui["series"],
            elem_id=kind + "-series",
            visible=kind == "macro",
        )
        symbol = (
            shared_symbol
            if shared_symbol is not None
            else gr.Textbox(
                value=cfg["defaults"]["company_symbols"].get(current_market(), ""),
                label=ui["symbol"],
                visible=kind != "macro",
                elem_id=kind + "-symbol",
            )
        )
        period = gr.Textbox(label=ui["period"], visible=kind != "macro", elem_id=kind + "-period")
        peers = gr.Textbox(label=ui["peers"], visible=kind != "macro", elem_id=kind + "-peers")
    with gr.Row():
        refresh = gr.Checkbox(label=ui["refresh"], value=False)
        load = gr.Button(ui["load"], variant="primary", elem_id=kind + "-load")
    status = gr.Markdown(elem_id=kind + "-status")
    if kind != "macro":
        gr.Markdown("Company financial analysis: mainland statement coverage; load once to inspect all sections.")
        titles = [*ui["financial_sections"], ui.get("financial_history", "Financial history")]
        section = gr.Radio(
            [(title, index) for index, title in enumerate(titles)],
            value=0,
            label="财务明细",
            elem_id="financial-analysis-sections",
        )
        statement = table("财务明细", 360, elem_id="financial-statement-details", elem_classes=["home-semantic-table"])
        finance_note = gr.Markdown("选择证券后点击读取数据。", elem_id="financial-statement-status")
        with gr.Accordion("财报披露记录", open=False):
            disclosure_status = gr.Markdown("读取财务数据后显示披露记录。")
            disclosures = table("报告期、公告日期与来源", 280, elem_id="financial-disclosures", compact=True)
    overview = table(ui["overview"], 420, elem_id=kind + "-overview", elem_classes=["home-semantic-table"])
    if kind == "macro":
        gr.HTML(macro_guide())
    chart = plot(label=ui["history"])
    with gr.Accordion(ui["raw"], open=False):
        raw = gr.JSON()
        snapshot = gr.Textbox(label=ui["snapshot"], interactive=False, elem_id=kind + "-snapshot")
    sources = gr.HTML(source_footer())
    raw.change(economic_sources, inputs=raw, outputs=sources, queue=False, show_progress="hidden")
    if kind != "macro":
        raw.change(
            safe(financial_disclosures, cancel_outputs=2),
            inputs=raw,
            outputs=[disclosure_status, disclosures],
            queue=False,
        )

        def show_statement(data, index):
            return financial_section(data, int(index or 0))

        for event in (raw.change, section.input):
            event(
                safe(show_statement, cancel_outputs=2),
                inputs=[raw, section],
                outputs=[statement, finance_note],
                queue=False,
            )
    load.click(
        safe(service.economic_load, section_styles=False),
        inputs=[kind_state, series, symbol, period, peers, refresh],
        outputs=[status, overview, chart, raw, snapshot],
    )
    if kind == "macro":
        return []
    return [
        (status, ""),
        (overview, []),
        (chart, None),
        (raw, {}),
        (snapshot, ""),
        (sources, source_footer()),
        (statement, []),
        (finance_note, ""),
        (disclosure_status, "读取财务数据后显示披露记录。"),
        (disclosures, []),
    ]
