"""Saved paper-account configuration and its shared scheduler task."""

import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from src.core.config import PROJECT_ROOT
from src.core.repository import Repository, json_loads
from src.core.timeutil import utc_now_iso
from src.data.hong_kong_calendar import sessions as hk_sessions
from src.engine.market.resource_pool import ResourcePoolService

from .account import PaperAccountService
from .execution import account_costs


@lru_cache(maxsize=1)
def policy() -> dict[str, Any]:
    return yaml.safe_load((PROJECT_ROOT / "egs/config/strategies/paper_monitoring.yaml").read_text(encoding="utf-8"))


def market_session(market, now=None):
    from src.scheduler.policies import _calendar_file_params, is_trading_day

    config = policy()["markets"][market]
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(config["timezone"]))
    day = local.date()
    stamp = local.strftime("%H:%M")
    in_hours = any(opening <= stamp < closing for opening, closing in config["sessions"])
    if market == "HK":
        trading = hk_sessions(day.isoformat(), day.isoformat())
        return local, bool(trading and in_hours), trading is not None
    calendar = _calendar_file_params({"calendar_market": config["calendar"]})
    covered = not calendar.get("_calendar_invalid") and (
        str(calendar["range_start"]) <= day.isoformat() <= str(calendar["range_end"])
    )
    return local, bool(covered and in_hours and is_trading_day(day, calendar)), covered


def market_close_batch(market, local, interval):
    closing = policy()["markets"][market]["sessions"][-1][1]
    close = datetime.fromisoformat(f"{local.date()}T{closing}").replace(tzinfo=local.tzinfo)
    return (
        close <= local < close + timedelta(minutes=interval) and market_session(market, close - timedelta(minutes=1))[1]
    )


def next_market_check(market, interval, now=None, *, close_only=False):
    from src.scheduler.policies import _calendar_file_params, is_trading_day

    config = policy()["markets"][market]
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(config["timezone"]))
    calendar = _calendar_file_params({"calendar_market": config["calendar"]}) if market != "HK" else None
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        trades = hk_sessions(day.isoformat(), day.isoformat()) if market == "HK" else is_trading_day(day, calendar)
        if not trades:
            continue
        for session_index, (opening, closing) in enumerate(config["sessions"]):
            first = datetime.fromisoformat(f"{day}T{opening}").replace(tzinfo=local.tzinfo)
            end = datetime.fromisoformat(f"{day}T{closing}").replace(tzinfo=local.tzinfo)
            last_session = session_index == len(config["sessions"]) - 1
            if close_only and not last_session:
                continue
            if close_only:
                first = end
            cursor = first + timedelta(minutes=(-first.minute) % interval)
            cutoff = end + timedelta(minutes=interval) if last_session else end
            while cursor < cutoff:
                if cursor > local:
                    return cursor.isoformat(timespec="minutes")
                cursor += timedelta(minutes=interval)
    return None


class PaperMonitoring:
    def __init__(self, repo=None):
        self.repo = repo or Repository()
        self.paper = PaperAccountService(self.repo)

    def accounts(self):
        from src.strategy.composition.accounts import PipelineAccounts

        manual = [("paper", row) for row in self.repo.list("paper_accounts", order_by="id DESC")]
        portfolio = [("portfolio", row) for row in PipelineAccounts().list()]
        return [
            (
                kind,
                row["id"],
                row["name"],
                row.get("market") or row.get("state", {}).get("monitor_request", {}).get("market"),
            )
            for kind, row in [*manual, *portfolio]
        ]

    def account(self, kind, account_id):
        if kind == "paper":
            return self.paper.get(account_id)
        if kind == "portfolio":
            from src.strategy.composition.accounts import PipelineAccounts

            return PipelineAccounts().detail(account_id)
        raise ValueError("Unknown paper account type")

    def settings(self, kind, account_id):
        account = self.account(kind, account_id)
        row = self.repo.db.query_one(
            "SELECT * FROM paper_account_settings WHERE account_kind=? AND account_id=?",
            (kind, account_id),
        )
        saved = json_loads(row["settings"], {}) if row else {}
        job = self.repo.get_optional("scheduled_jobs", row["job_id"]) if row and row["job_id"] else None
        market = (
            saved.get("market")
            or account.get("market")
            or account.get("state", {}).get("monitor_request", {}).get("market")
            or "CN"
        )
        return {
            "market": market,
            "strategy_id": account.get("strategy_id"),
            "version_id": account.get("version_id"),
            "interval": policy()["default_minutes"],
            "pool_id": None,
            "universe_symbols": [],
            "automated": False,
            "cadence": "close" if kind == "portfolio" else "daily",
            "parameters": {},
            **saved,
            "enabled": bool(job and job["enabled"]),
            "job_id": job["id"] if job else None,
            "last_run_at": job["last_run_at"] if job else None,
            "next_run_at": next_market_check(market, saved["interval"], close_only=kind == "portfolio")
            if job and job["enabled"]
            else None,
        }

    def market_editable(self, kind, account):
        if kind == "portfolio":
            return not (account.get("last_as_of") or account.get("state", {}).get("monitor_request"))
        identifier = account["id"]
        return not any(
            self.repo.db.scalar(f"SELECT 1 FROM {table} WHERE account_id=? LIMIT 1", (identifier,))
            for table in ("paper_orders", "paper_positions")
        ) and not self.repo.db.scalar(
            "SELECT 1 FROM paper_account_cycles WHERE account_kind='paper' AND account_id=? LIMIT 1", (identifier,)
        )

    def pool_symbols(self, pool_id, market):
        if not pool_id:
            return []
        self.repo.get("resource_pools", int(pool_id))
        return [
            item["symbol"]
            for item in ResourcePoolService(self.repo).list_items(int(pool_id))
            if item["market"] == market
        ]

    def universe(self, settings):
        if settings["pool_id"]:
            return self.pool_symbols(settings["pool_id"], settings["market"])
        return settings["universe_symbols"]

    def save(self, kind, account_id, values):
        from src.scheduler.cron import next_run_iso
        from src.scheduler.executor import SchedulerService

        account = self.account(kind, account_id)
        current = self.settings(kind, account_id)
        selected = {
            key: values.get(key, current[key])
            for key in ("market", "strategy_id", "interval", "pool_id", "parameters", "automated", "universe_symbols")
        }
        selected["market"] = str(selected["market"]).upper()
        market = selected["market"]
        if market not in policy()["markets"]:
            raise ValueError("Choose a market compatible with the account")
        market_changed = market != current["market"]
        if market_changed:
            if not self.market_editable(kind, account):
                raise ValueError("账户已有交易记录。请为另一个市场新建账户。")
            selected["universe_symbols"] = []
        costs = self._resolved_cost_change(kind, account, market, market_changed, values)
        selected["interval"] = int(selected["interval"])
        if selected["interval"] not in policy()["interval_minutes"]:
            raise ValueError("Unsupported monitoring interval")
        selected["pool_id"] = int(selected["pool_id"]) if selected["pool_id"] else None
        imports = selected["universe_symbols"]
        if (
            not isinstance(imports, list)
            or any(not isinstance(item, str) or not item or len(item) > 20 for item in imports)
            or len(imports) > policy()["max_symbols"]
        ):
            raise ValueError("Invalid imported backtest universe")
        selected["universe_symbols"] = list(dict.fromkeys(imports))
        symbols = self.universe(selected)
        if selected["automated"] and not 0 < len(symbols) <= policy()["max_symbols"]:
            raise ValueError("Select a non-empty resource pool within the supported size limit")
        selected.update(self._strategy_configuration(kind, account, selected))
        if selected.get("cadence") != "quote":
            selected["interval"] = policy()["default_minutes"]
        enabled = values.get("enabled", current["enabled"])
        if type(enabled) is not bool or type(selected["automated"]) is not bool:
            raise ValueError("Monitoring and automation settings must be true or false")
        cron = f"*/{selected['interval']} * * * *"
        target = {"managed_paper_account": True, "account_kind": kind, "account_id": account_id}
        now = utc_now_iso()
        with self.repo.db.transaction(immediate=True):
            if market_changed and not self.market_editable(kind, self.account(kind, account_id)):
                raise ValueError("账户已有交易记录。请为另一个市场新建账户。")
            saved_row = self.repo.db.query_one(
                "SELECT job_id FROM paper_account_settings WHERE account_kind=? AND account_id=?", (kind, account_id)
            )
            job_id = saved_row["job_id"] if saved_row else None
            if job_id:
                self.repo.update(
                    "scheduled_jobs",
                    job_id,
                    {
                        "enabled": int(enabled),
                        "cron_expr": cron,
                        "next_run_at": next_run_iso(cron) if enabled else None,
                        "updated_at": now,
                    },
                )
            else:
                job_id = SchedulerService(self.repo).create(
                    {
                        "name": f"Paper {kind} #{account_id}",
                        "job_type": "paper_check",
                        "target": target,
                        "cron": cron,
                        "enabled": enabled,
                    },
                    reload_runtime=False,
                )["id"]
            self.repo.db.execute(
                "INSERT INTO paper_account_settings VALUES(?,?,?,?,?) ON CONFLICT(account_kind,account_id) DO UPDATE SET "
                "settings=excluded.settings,job_id=excluded.job_id,updated_at=excluded.updated_at",
                (kind, account_id, json.dumps(selected, ensure_ascii=False, allow_nan=False), job_id, now),
            )
            if kind == "paper":
                adjustment = {"strategy_id": selected["strategy_id"], "updated_at": now}
                if costs:
                    adjustment.update(market=market, currency=costs["currency"], execution_costs=json.dumps(costs))
                self.repo.update("paper_accounts", account_id, adjustment)
                if market_changed:
                    self.paper._snapshot(account_id, revalue=False)
            elif account["state"].get("monitor_enabled"):
                from src.strategy.composition.accounts import PipelineAccounts

                PipelineAccounts().monitor(account_id, False)
        return self.settings(kind, account_id)

    @staticmethod
    def _resolved_cost_change(kind, account, market, changed, values):
        if kind != "paper" or not changed and "execution_costs" not in values:
            return None
        before = json_loads(account.get("execution_costs"), {})
        overrides = values.get("execution_costs") or {}
        keys = {
            "profile",
            "buy_commission_rate",
            "sell_commission_rate",
            "minimum_commission",
            "slippage_mode",
            "slippage_rate",
            "slippage_ticks",
        }
        if not isinstance(overrides, dict) or set(overrides) - keys:
            raise ValueError("Unsupported account execution-cost field")
        if not changed:
            overrides = {
                **{key: before[key] for key in before.get("explicit_fields", []) if key in before},
                **overrides,
            }
        return account_costs(market, overrides)

    def _strategy_configuration(self, kind, account, selected):
        if kind == "portfolio":
            from src.strategy.composition.config import config
            from src.strategy.composition.store import PipelineStore

            store = PipelineStore()
            version = store.version(account["version_id"], True)
            if selected["market"] not in config()["defaults"]["instruments"]:
                raise ValueError("The portfolio engine does not support this market")
            return {
                "strategy_id": version["strategy_id"],
                "version_id": version["id"],
                "parameters": {},
                "cadence": "close",
            }
        strategy_id = int(selected["strategy_id"]) if selected["strategy_id"] else None
        if not strategy_id:
            if selected["automated"]:
                raise ValueError("Select a strategy before enabling simulated execution")
            return {"strategy_id": None, "parameters": {}, "cadence": "quote"}
        from src.strategy.execution_policy import execution_kind, source_digest
        from src.strategy.parameters import StrategyParameters

        parameters = StrategyParameters(self.repo)
        resolved = parameters.resolve(strategy_id, selected["parameters"])
        path = parameters.store.storage.resolve(resolved["strategy"]["file_path"])
        validation = parameters.store.validator.validate_source(resolved["source"])
        capabilities = set(validation["capabilities"])
        cadence = "daily" if "bar" in capabilities else "quote" if "tick" in capabilities else "manual"
        if selected["automated"]:
            if parameters.store.get(strategy_id, include_code=False)["status"] != "可用" or cadence == "manual":
                raise ValueError("Select an enabled strategy with a daily or quote trigger")
            if "pipeline_version" in resolved["resolved_params"]:
                raise ValueError("Select a portfolio account for published graph strategies")
            execution_kind(path)
        return {
            "strategy_id": strategy_id,
            "strategy_version": resolved["strategy"]["version"],
            "strategy_digest": source_digest(path),
            "parameters": resolved["resolved_params"],
            "cadence": cadence,
        }
