"""A disposable process bounds remote model/task work without blocking the gateway."""

import json
import sys

from loguru import logger

from src.notifications.config import config as notification_config

from .actions import PlatformActions
from .store import ChannelStore


def execute_request(store, identifier):
    record = store.db.query_one("SELECT * FROM channel_requests WHERE id=?", (identifier,))
    if not record or record["status"] != "running":
        return
    try:
        response = PlatformActions(store).execute(identifier)
        current = store.owned_request(record["binding_id"], identifier)
        status = "completed"
        if json.loads(record["action"])["op"] == "run":
            domain_status = json.loads(response).get("status")
            policy = notification_config()
            status = (
                "failed"
                if domain_status in policy["failed"]
                else "partial"
                if domain_status in policy["partial"]
                else "completed"
                if domain_status in policy["completed"]
                else "uncertain"
            )
        store.update_request(identifier, status, kind=current["kind"], task_id=current["task_id"], response=response)
    except Exception as exc:
        current = store.owned_request(record["binding_id"], identifier)
        status = "cancelled" if isinstance(exc, InterruptedError) else "failed"
        store.update_request(
            identifier, status, kind=current["kind"], task_id=current["task_id"], response=type(exc).__name__
        )
        logger.warning("Remote action ended | request_id={} error_type={}", identifier, type(exc).__name__)


if __name__ == "__main__":
    execute_request(ChannelStore(), sys.argv[1])
