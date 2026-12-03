"""Own submitted conversation turns independently of browser subscriptions."""

from _thread import LockType
from contextvars import copy_context
from dataclasses import dataclass
from threading import RLock, Thread

from src.core.config import get_settings
from src.core.page_work import CURRENT_PAGE
from src.core.stream_control import STREAM_STOP
from src.core.task_control import TaskEvent, lease_alive


@dataclass
class Turn:
    stop: TaskEvent
    thread: Thread
    text: str = ""


_GUARD = RLock()
_ACTIVE: dict[tuple[str, int], Turn] = {}


def _key(session_id):
    return str(get_settings().db_path), session_id


def update(session_id, repo):
    with _GUARD:
        turn = _ACTIVE.get(_key(session_id))
        if turn:
            return True, turn.text
        return lease_alive("ai_workspace", session_id, repo), ""


def start(service, session_id, payload, bundle, lock: LockType, limit, display_chars):
    key = _key(session_id)
    stop = None
    try:
        stop = TaskEvent("ai_workspace", session_id, service.repo, limit=limit)
        context = copy_context()

        def execute():
            page = CURRENT_PAGE.set(None)
            stream = STREAM_STOP.set(turn.stop)
            try:
                for event in service._send_locked(session_id, payload, bundle):
                    if event["type"] == "message":
                        with _GUARD:
                            chunk = str(event["data"].get("text") or "")
                            turn.text += chunk[: max(0, display_chars - len(turn.text))]
            finally:
                STREAM_STOP.reset(stream)
                CURRENT_PAGE.reset(page)
                with _GUARD:
                    _ACTIVE.pop(key, None)
                turn.stop.close()
                lock.release()

        turn = Turn(stop, Thread(target=context.run, args=(execute,), daemon=True, name="ai-workspace-turn"))
        with _GUARD:
            _ACTIVE[key] = turn
            turn.thread.start()
    except BaseException:
        with _GUARD:
            _ACTIVE.pop(key, None)
        if stop:
            stop.close()
        lock.release()
        raise


def shutdown():
    with _GUARD:
        turns = list(_ACTIVE.values())
    for turn in turns:
        turn.stop.set()
    for turn in turns:
        turn.thread.join(timeout=turn.stop.lease.policy["cancel_poll_seconds"])
