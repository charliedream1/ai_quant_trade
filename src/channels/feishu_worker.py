"""SDK long connection isolated from the application's asyncio lifecycle."""

import importlib
import json
import sys
import time

from .commands import CommandRouter
from .config import credentials
from .feishu import FeishuTransport, feishu_message
from .store import ChannelStore


def run(owner):
    store = ChannelStore()
    router = CommandRouter(store)
    try:
        sdk = importlib.import_module("lark_oapi")
        values = credentials("feishu", store.cfg)
        if not values["app_id"] or not values["app_secret"]:
            raise PermissionError("Missing credentials")
        transport = FeishuTransport(store, None)
        try:
            bot_id = transport.identity()
        finally:
            transport.close()

        def receive(data):
            active = store.db.query_one(
                "SELECT owner,expires,status FROM task_leases WHERE kind='messaging' AND task_key='gateway'"
            )
            if (
                not active
                or active["owner"] != owner
                or active["expires"] <= time.time()
                or active["status"] != "running"
            ):
                return
            event = feishu_message(json.loads(sdk.JSON.marshal(data)), bot_id)
            if event:
                router.handle(event)
            store.state("health:feishu", {"status": "online", "error_type": "", "updated": time.time()})

        handler = sdk.EventDispatcherHandler.builder("", "").register_p2_im_message_receive_v1(receive).build()
        domain = store.cfg["channels"]["feishu"]["api_urls"][store.cfg["channels"]["feishu"]["domain"]]
        sdk.ws.Client(
            values["app_id"], values["app_secret"], event_handler=handler, log_level=sdk.LogLevel.ERROR, domain=domain
        ).start()
    except Exception as exc:
        store.state("health:feishu", {"status": "degraded", "error_type": type(exc).__name__, "updated": time.time()})


if __name__ == "__main__":
    run(sys.argv[1])
