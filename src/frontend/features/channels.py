"""Messaging configuration lives outside the existing large admin feature module."""

import html
import importlib
import io

import gradio as gr
from src.channels.config import channel_config
from src.channels.management import ChannelManagement
from src.frontend.common.callbacks import safe


def qr_html(url):
    qr = importlib.import_module("qrcode")
    factory = importlib.import_module("qrcode.image.svg")
    output = io.BytesIO()
    qr.make(url, image_factory=factory.SvgPathImage).save(output)
    return output.getvalue().decode("utf-8") + "<p>" + html.escape(url) + "</p>"


def render_channels():
    cfg = channel_config()
    ui = cfg["ui"]
    with gr.Tab(ui["title"]):
        gr.Markdown(ui["description"])
        with gr.Row():
            refresh = gr.Button(ui["refresh"])
            start = gr.Button(ui["start"])
            stop = gr.Button(ui["stop"])
        status = gr.JSON(label=ui["status"])
        with gr.Row():
            name = gr.Dropdown(list(cfg["channels"]), value="feishu", label=ui["channel"])
            enable = gr.Button(ui["enable"])
            disable = gr.Button(ui["disable"])
        with gr.Row():
            begin = gr.Button(ui["begin_qr"])
            poll = gr.Button(ui["poll_qr"])
            cancel = gr.Button(ui["cancel_qr"])
        qr = gr.HTML()
        login_status = gr.JSON(label=ui["qr_status"])
        with gr.Row():
            binding = gr.Textbox(label=ui["binding_id"])
            code = gr.Textbox(label=ui["code"], type="password")
        permissions = gr.CheckboxGroup(cfg["permissions"], value=["query"], label=ui["permissions"])
        sources = gr.CheckboxGroup(cfg["sources"], label=ui["sources"])
        severities = gr.CheckboxGroup(cfg["severities"], value=["warning", "critical"], label=ui["severities"])
        with gr.Row():
            libraries = gr.Textbox(label=ui["libraries"], lines=2)
            templates = gr.Textbox(label=ui["templates"], lines=2)
        with gr.Row():
            approve = gr.Button(ui["approve"], variant="primary")
            revoke = gr.Button(ui["revoke"])
            test = gr.Button(ui["test"])

        def snapshot(*_):
            return ChannelManagement().snapshot()

        def toggle_gateway(enabled):
            ChannelManagement().gateway(enabled)
            return snapshot()

        def toggle_channel(selected, enabled):
            ChannelManagement().channel(selected, enabled)
            return snapshot()

        def grant(identifier, pairing, permitted, subscribed, levels, library_names, template_names):
            ChannelManagement().store.grant(
                identifier,
                pairing,
                {
                    "permissions": permitted,
                    "sources": subscribed,
                    "severities": levels,
                    "libraries": library_names.splitlines(),
                    "templates": template_names.splitlines(),
                },
            )
            return snapshot()

        def revoke_binding(identifier):
            ChannelManagement().store.revoke(identifier)
            return snapshot()

        def send_test(identifier):
            ChannelManagement().test_message(identifier)
            return snapshot()

        def qr_begin():
            result = ChannelManagement().login("begin")
            return qr_html(result["url"]), result

        refresh.click(safe(snapshot), outputs=status)
        start.click(safe(lambda: toggle_gateway(True)), outputs=status)
        stop.click(safe(lambda: toggle_gateway(False)), outputs=status)
        enable.click(safe(lambda selected: toggle_channel(selected, True)), inputs=name, outputs=status)
        disable.click(safe(lambda selected: toggle_channel(selected, False)), inputs=name, outputs=status)
        approve.click(
            safe(grant), inputs=[binding, code, permissions, sources, severities, libraries, templates], outputs=status
        )
        revoke.click(safe(revoke_binding), inputs=binding, outputs=status)
        test.click(safe(send_test), inputs=binding, outputs=status)
        begin.click(safe(qr_begin), outputs=[qr, login_status])
        poll.click(safe(lambda: ChannelManagement().login("poll")), outputs=login_status)
        cancel.click(safe(lambda: ("", ChannelManagement().login("cancel"))), outputs=[qr, login_status])
