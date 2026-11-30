"""One leased gateway per database with process-bounded remote action workers."""

import threading
import time

from loguru import logger

from src.core.task_control import TaskLease
from src.notifications.sources import synchronize
from src.notifications.store import NotificationStore

from .commands import CommandRouter
from .config import channel_config
from .delivery import collect_notifications, collect_results, deliver
from .feishu import FeishuTransport, spawn_module, stop_process
from .store import ChannelStore
from .transport import ThreadTransport
from .wecom import WecomTransport
from .weixin import WeixinTransport


class Gateway:
    def __init__(self, store=None):
        self.store = store or ChannelStore()
        self.stop = threading.Event()
        self.thread = None
        self.adapters: dict = {}
        self.processes: dict = {}
        self.lease: TaskLease | None = None
        self.reconciled = 0.0
        self.last_send: dict = {}

    def owned(self):
        return bool(self.lease and not self.stop.is_set() and not self.lease.cancelled())

    def start(self):
        if not self.thread or not self.thread.is_alive():
            self.stop.clear()
            self.thread = threading.Thread(target=self._run, name="messaging-gateway", daemon=True)
            self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                self.lease = TaskLease("messaging", "gateway", self.store.repo)
                self.store.recover()
                while self.owned():
                    try:
                        self.tick()
                    except Exception as exc:
                        logger.warning("Messaging cycle failed | error_type={}", type(exc).__name__)
                        self.store.state("gateway:error", type(exc).__name__)
                    self.stop.wait(self.store.cfg["runtime"]["tick_seconds"])
            except ValueError:
                self.stop.wait(self.store.cfg["runtime"]["retry_seconds"])
            finally:
                self._close_owned()

    def tick(self):
        self.store.cfg = channel_config()
        self._transports()
        self._workers()
        if time.monotonic() - self.reconciled >= self.store.cfg["runtime"]["reconcile_seconds"]:
            synchronize(NotificationStore(self.store.repo))
            self.store.maintenance()
            self.reconciled = time.monotonic()
        collect_notifications(self.store)
        collect_results(self.store)
        ready = {
            name: adapter
            for name, adapter in self.adapters.items()
            if time.monotonic() - self.last_send.get(name, 0) >= self.store.cfg["runtime"]["rate_seconds"]
        }
        deliver(self.store, ready, self.owned)
        for name in ready:
            self.last_send[name] = time.monotonic()

    def _transports(self):
        router = CommandRouter(self.store)

        def receive(message):
            if self.owned():
                router.handle(message)

        for name, policy in self.store.cfg["channels"].items():
            option = self.store.db.query_one("SELECT enabled FROM channel_options WHERE channel=?", (name,))
            enabled = bool(option["enabled"]) if option else policy["enabled"]
            if not enabled and name in self.adapters:
                self.adapters.pop(name).close()
            if enabled and name not in self.adapters:
                adapter: ThreadTransport
                if name == "feishu":
                    adapter = FeishuTransport(self.store, receive, self.lease.owner if self.lease else "")
                elif name == "weixin":
                    adapter = WeixinTransport(self.store, receive)
                else:
                    adapter = WecomTransport(self.store, receive)
                self.adapters[name] = adapter
                adapter.start()

    def _workers(self):
        cfg = self.store.cfg["runtime"]
        for identifier, (process, stamp) in tuple(self.processes.items()):
            if process.poll() is None and time.monotonic() - stamp <= cfg["request_timeout_seconds"]:
                continue
            timed_out = process.poll() is None
            if timed_out:
                stop_process(process, cfg["shutdown_seconds"])
            row = self.store.db.query_one("SELECT * FROM channel_requests WHERE id=?", (identifier,))
            if row and row["status"] == "running":
                self.store.update_request(
                    identifier,
                    "uncertain",
                    kind=row["kind"],
                    task_id=row["task_id"],
                    response="Worker timeout" if timed_out else "Worker interrupted",
                )
            self.processes.pop(identifier)
        capacity = cfg["workers"] - len(self.processes)
        rows = self.store.db.query(
            "SELECT * FROM channel_requests WHERE status='accepted' ORDER BY created LIMIT ?", (capacity,)
        )
        for row in rows:
            binding = self.store.binding(row["binding_id"])
            if row["cancel_requested"] or not binding["approved"] or binding["revision"] != row["grant_revision"]:
                self.store.update_request(row["id"], "cancelled")
                continue
            with self.store.db.transaction():
                claimed = self.store.db.execute(
                    "UPDATE channel_requests SET status='running',updated=? WHERE id=? AND status='accepted'",
                    (time.time(), row["id"]),
                )
            if claimed.rowcount:
                try:
                    process = spawn_module("src.channels.worker", row["id"])
                    self.processes[row["id"]] = process, time.monotonic()
                except OSError:
                    self.store.update_request(row["id"], "failed", response="Worker could not start")

    def _close_owned(self):
        for adapter in self.adapters.values():
            adapter.close()
        self.adapters.clear()
        for identifier, (process, _) in self.processes.items():
            stop_process(process, self.store.cfg["runtime"]["shutdown_seconds"])
            row = self.store.db.query_one("SELECT * FROM channel_requests WHERE id=?", (identifier,))
            if row and row["status"] == "running":
                self.store.update_request(
                    identifier, "uncertain", kind=row["kind"], task_id=row["task_id"], response="Gateway stopped"
                )
        self.processes.clear()
        if self.lease:
            self.lease.close()
            self.lease = None

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=self.store.cfg["runtime"]["shutdown_seconds"] * (len(self.adapters) + 2))


GATEWAY: Gateway | None = None
LOCK = threading.RLock()


def start_gateway():
    global GATEWAY
    with LOCK:
        if channel_config()["enabled"] and GATEWAY is None:
            GATEWAY = Gateway()
            GATEWAY.start()


def stop_gateway():
    global GATEWAY
    with LOCK:
        if GATEWAY:
            GATEWAY.close()
            GATEWAY = None
