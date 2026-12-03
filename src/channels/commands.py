"""Deterministic remote commands; model text never authorizes a mutation."""

import json

from src.core.exceptions import BusinessError

from .actions import PlatformActions
from .privacy import safe_text


class CommandRouter:
    def __init__(self, store):
        self.store, self.actions = store, PlatformActions(store)

    def handle(self, message):
        cfg = self.store.cfg
        if message.channel not in cfg["channels"] or not all(
            (message.message_id, message.sender, message.conversation)
        ):
            return ""
        if (
            max(len(message.sender), len(message.conversation), len(message.message_id))
            > cfg["runtime"]["max_message_chars"]
        ):
            return ""
        if message.group and not message.mentioned or message.group and message.channel == "weixin":
            return ""
        if not message.text.strip() or len(message.text) > cfg["runtime"]["max_message_chars"]:
            return ""
        with self.store.db.transaction():
            if not self.store.consume_inbound(message):
                return ""
            binding = self.store.identify(message)
            if not binding or not binding["approved"]:
                code = self.store.pairing(message)
                if code:
                    binding = self.store.identify(message)
                    text = cfg["messages"]["pairing"].format(code=code)
                    self.store.enqueue(binding["id"], "pair:" + message.message_id, text)
                return ""
            try:
                text = self._authorized(binding, message.text.strip())
            except (PermissionError, ValueError, KeyError, TypeError, BusinessError):
                text = cfg["messages"]["denied"]
            if text:
                self.store.enqueue(binding["id"], "reply:" + message.message_id, text)
            return text

    def _authorized(self, binding, text):
        command, _, argument = text.partition(" ")
        command = command.lower()
        messages = self.store.cfg["messages"]
        if command in {"/help", "/status", "/jobs", "/task", "/report"}:
            self.store.authorize(binding["id"], "query")
            return self._query(binding, command, argument.strip())
        if command == "/confirm":
            action = self.store.confirm(binding["id"], argument.strip())
            self.actions.validate(binding, action)
            if action["op"] == "cancel":
                return self.actions._cancel(binding, action)
            return self._submit(binding, action)
        if command in {"/run", "/cancel", "/enable", "/disable"}:
            permission = "run" if command == "/run" else "cancel" if command == "/cancel" else "schedule"
            self.store.authorize(binding["id"], permission)
            if command == "/run":
                action = self.actions.template(binding, argument.strip())
            elif command == "/cancel":
                target = self.store.owned_request(binding["id"], argument.strip())
                action = {"op": "cancel", "request_id": target["id"]}
            else:
                action = self.actions.schedule(binding, int(argument), command == "/enable")
            preview = json.dumps(action, ensure_ascii=False)
            if len(preview) > self.store.cfg["runtime"]["preview_chars"]:
                raise ValueError("Action requires local review because its preview is too long")
            code = self.store.preview(binding, action)
            return messages["confirm"].format(
                action=safe_text(preview, self.store.cfg["runtime"]["preview_chars"]),
                code=code,
            )
        if command == "/plan":
            self.store.authorize(binding["id"], "plan_job")
            action = {
                "op": "plan_job",
                "text": safe_text(argument.strip(), self.store.cfg["runtime"]["max_message_chars"]),
            }
            self.actions.validate(binding, action)
            return self._submit(binding, action)
        self.store.authorize(binding["id"], "ask")
        if command == "/kb":
            library, _, question = argument.partition(" ")
            if not question.strip():
                raise ValueError("Question missing")
            action = {
                "op": "kb",
                "library": library,
                "text": safe_text(question, self.store.cfg["runtime"]["max_message_chars"]),
            }
        elif text.startswith("/") and command not in {"/ask", "/ai"}:
            raise ValueError("Unknown command")
        else:
            question = argument if command in {"/ask", "/ai"} else text
            if not question.strip():
                raise ValueError("Question missing")
            action = {"op": "ask", "text": safe_text(question, self.store.cfg["runtime"]["max_message_chars"])}
        self.actions.validate(binding, action)
        return self._submit(binding, action)

    def _submit(self, binding, action):
        count = self.store.db.scalar("SELECT COUNT(*) FROM channel_requests WHERE status IN ('accepted','running')")
        if count >= self.store.cfg["runtime"]["max_pending"]:
            return self.store.cfg["messages"]["busy"]
        identifier = self.store.request(binding["id"], action)
        return self.store.cfg["messages"]["accepted"].format(request_id=identifier)

    def _query(self, binding, command, argument):
        if command == "/help":
            return self.store.cfg["messages"]["help"]
        if command == "/status":
            rows = self.store.db.query(
                "SELECT status,COUNT(*) AS count FROM channel_requests WHERE binding_id=? GROUP BY status",
                (binding["id"],),
            )
            return json.dumps({"channel": binding["channel"], "requests": rows}, ensure_ascii=False)
        if command == "/jobs":
            return json.dumps({"templates": json.loads(binding["templates"])}, ensure_ascii=False)
        row = self.store.owned_request(binding["id"], argument)
        return json.dumps(
            {key: row[key] for key in ("id", "status", "kind", "task_id", "response")}, ensure_ascii=False
        )
