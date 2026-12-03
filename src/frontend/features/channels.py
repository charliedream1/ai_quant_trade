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


def connection_overview(snapshot):
    gateway = "消息网关运行中" if snapshot.get("gateway_active") else "消息网关已停用"
    names = {"feishu": "飞书", "weixin": "微信", "wecom": "企业微信"}
    rows = []
    for channel in snapshot.get("channels", []):
        label = names[channel["channel"]]
        checks = (
            "渠道已启用" if channel["enabled"] else "渠道已停用",
            "凭据已配置" if channel["configured"] else "待配置凭据",
            "依赖已就绪" if channel["dependency_ready"] else "缺少依赖",
        )
        health = html.escape(str(channel["health"].get("status", "")))
        rows.append(f"<li><strong>{label}</strong> · {' · '.join(checks)} · <code>{health}</code></li>")
    return f"<section><strong>{gateway}</strong><ul>{''.join(rows)}</ul></section>"


def render_channels(tab_title=None, load_event=None):
    cfg = channel_config()
    ui = cfg["ui"]
    with gr.Tab(tab_title or ui["title"]):
        gr.Markdown(ui["description"])
        overview = gr.HTML()
        refresh = gr.Button(ui["refresh"], elem_id="mobile-push-refresh")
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
        with gr.Accordion("高级设置", open=False):
            with gr.Row():
                start = gr.Button(ui["start"])
                stop = gr.Button(ui["stop"])
        with gr.Accordion("绑定、发送及连接诊断", open=False):
            status = gr.JSON(label=ui["status"])

        def snapshot(*_):
            value = ChannelManagement().snapshot()
            return connection_overview(value), value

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

        outputs = [overview, status]
        refresh.click(safe(snapshot, cancel_outputs=2), outputs=outputs)
        if load_event is not None:
            load_event(safe(snapshot, cancel_outputs=2), outputs=outputs, queue=False)
        start.click(safe(lambda: toggle_gateway(True), cancel_outputs=2), outputs=outputs)
        stop.click(safe(lambda: toggle_gateway(False), cancel_outputs=2), outputs=outputs)
        enable.click(
            safe(lambda selected: toggle_channel(selected, True), cancel_outputs=2), inputs=name, outputs=outputs
        )
        disable.click(
            safe(lambda selected: toggle_channel(selected, False), cancel_outputs=2), inputs=name, outputs=outputs
        )
        approve.click(
            safe(grant, cancel_outputs=2),
            inputs=[binding, code, permissions, sources, severities, libraries, templates],
            outputs=outputs,
        )
        revoke.click(safe(revoke_binding, cancel_outputs=2), inputs=binding, outputs=outputs)
        test.click(safe(send_test, cancel_outputs=2), inputs=binding, outputs=outputs)
        begin.click(safe(qr_begin), outputs=[qr, login_status])
        poll.click(safe(lambda: ChannelManagement().login("poll")), outputs=login_status)
        cancel.click(safe(lambda: ("", ChannelManagement().login("cancel"))), outputs=[qr, login_status])
