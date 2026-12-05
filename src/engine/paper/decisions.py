"""Run the account's stored strategy against completed daily observations."""

import json
from datetime import date, timedelta
from hashlib import sha256
from typing import Any

from src.core.exceptions import BusinessError, ErrorCode
from src.core.repository import json_loads
from src.core.timeutil import utc_now_iso
from src.data import DataSourceManager
from src.data.backtest_history import load_history
from src.strategy.execution_policy import source_digest
from src.strategy.loader import StrategyLoader
from src.strategy.ports import MarketEvent, StrategyContext

from .monitoring import PaperMonitoring, market_close_batch, market_session, policy


def run_monitor(kind, account_id, *, now=None):
    jobs = PaperMonitoring()
    state = jobs.settings(kind, account_id)
    local, open_for_trading, covered = market_session(state["market"], now)
    close_batch = covered and market_close_batch(state["market"], local, state["interval"])
    if not open_for_trading and not close_batch:
        return {"skipped": True, "reason": "Outside a verified market session", "account_id": account_id}
    if kind == "portfolio":
        if not close_batch:
            return {"skipped": True, "reason": "Portfolio accounts use completed daily bars", "account_id": account_id}
        return _portfolio_cycle(jobs, account_id, state, local.date())
    result: dict[str, Any] = {"account_id": account_id, "matched_count": 0}
    if open_for_trading:
        result["matched_count"] = jobs.paper.match_orders(account_id, revalue=False)["matched_count"]
    if state["automated"] and open_for_trading:
        result.update(_paper_cycle(jobs, account_id, state, local.date()))
    result["overview"] = jobs.paper.snapshot(account_id)
    return result


def _cycle(jobs, kind, account_id, day, settings):
    """Freeze the input universe for retries of this daily decision."""
    stamp = day.isoformat()
    with jobs.repo.db.transaction(immediate=True):
        row = jobs.repo.db.query_one(
            "SELECT * FROM paper_account_cycles WHERE account_kind=? AND account_id=? AND decision_date=?",
            (kind, account_id, stamp),
        )
        if row:
            return row["status"], json_loads(row["snapshot"], {})
        symbols = jobs.universe(settings)
        if settings["automated"] and not 0 < len(symbols) <= policy()["max_symbols"]:
            raise ValueError("The configured resource pool is empty or exceeds the supported size")
        frozen = {**settings, "symbols": symbols}
        _save_cycle(jobs, kind, account_id, stamp, "pending", frozen)
    return "pending", frozen


def _save_cycle(jobs, kind, account_id, stamp, status, frozen):
    jobs.repo.db.execute(
        "INSERT INTO paper_account_cycles VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(account_kind,account_id,decision_date) DO UPDATE SET "
        "status=excluded.status,snapshot=excluded.snapshot,updated_at=excluded.updated_at",
        (kind, account_id, stamp, status, json.dumps(frozen, ensure_ascii=False, allow_nan=False), utc_now_iso()),
    )


def _paper_cycle(jobs, account_id, settings, day):
    status, frozen = _cycle(jobs, "paper", account_id, day, settings)
    if status == "completed":
        return {"decision": "Already executed for this session"}
    # Save the exact signal list before sending orders so retries use the same inputs and identities.
    if "signals" not in frozen:
        frozen["signals"] = _daily_signals(jobs, account_id, frozen, day)
        _save_cycle(jobs, "paper", account_id, day.isoformat(), "pending", frozen)
    orders, rejected = _apply_signals(jobs, account_id, frozen["signals"], day)
    frozen.update(orders=orders, rejected=rejected)
    _save_cycle(jobs, "paper", account_id, day.isoformat(), "completed", frozen)
    return {"decision": "Completed", "orders": orders, "rejected": rejected}


def _daily_signals(jobs, account_id, frozen, day):
    market = frozen["market"]
    row = jobs.repo.get("strategies", frozen["strategy_id"])
    loader = StrategyLoader()
    source = loader.storage.resolve(row["file_path"])
    if row["status"] != "可用" or source_digest(source) != frozen["strategy_digest"]:
        raise ValueError("The configured strategy changed. Review and save the configuration again")
    data = DataSourceManager(market=market)
    last = day - timedelta(days=1)
    first = last - timedelta(days=policy()["warmup_calendar_days"])
    symbols = frozen["symbols"]
    histories = {
        symbol: load_history(data, symbol, first.isoformat(), last.isoformat(), "qfq")["kline"] for symbol in symbols
    }
    context = StrategyContext(
        params=frozen["parameters"],
        symbols=symbols,
        mode="paper",
        account=jobs.paper.overview(account_id),
    )
    adapter = loader.load_from_file(row["file_path"], params=context.params).adapter
    signals: list[dict[str, Any]] = []
    try:
        adapter.on_start(context)
        for symbol, bars in histories.items():
            # Providers return chronological bars. Mock provider uses synthetic D-* labels.
            eligible = [
                bar
                for bar in bars
                if str(bar["date"])[:10] <= last.isoformat() or (data.is_mock and str(bar["date"]).startswith("D-"))
            ]
            for index, bar in enumerate(eligible):
                event = MarketEvent.from_mapping({**bar, "symbol": symbol})
                result = adapter.on_bar(event, context)
                if index == len(eligible) - 1:
                    signals.extend(signal.to_dict() for signal in result if signal.symbol in symbols)
    finally:
        adapter.on_stop(context)
    return signals


def _apply_signals(jobs, account_id, signals, day):
    orders, rejected = [], []
    for index, signal in enumerate(signals):
        if signal["side"] not in {"buy", "sell"}:
            continue
        quantity = int(signal["quantity"])
        if not quantity and signal["side"] == "sell":
            position = next(
                (row for row in jobs.paper.positions(account_id) if row["symbol"] == signal["symbol"]),
                None,
            )
            quantity = int(position["available_qty"]) if position else 0
        if quantity <= 0:
            continue
        key = sha256(f"{day}:{index}:{signal['symbol']}:{signal['side']}".encode()).hexdigest()
        try:
            order = jobs.paper.order(
                account_id,
                {
                    "symbol": signal["symbol"],
                    "side": signal["side"],
                    "quantity": quantity,
                    "order_type": "limit" if signal.get("price") else "market",
                    "price": signal.get("price"),
                },
                execution_key=key,
            )
            orders.append(order["order_id"])
        except BusinessError as exc:
            if exc.code != ErrorCode.PAPER_ORDER_REJECTED:
                raise
            rejected.append({"symbol": signal["symbol"], "reason": str(exc)})
    return orders, rejected


def _portfolio_cycle(jobs, account_id, settings, day: date):
    from src.strategy.composition.service import PipelineService

    service = PipelineService()
    if not settings["automated"]:
        row = service.start(
            {
                "account_id": account_id,
                "market": settings["market"],
                "mode": "paper",
                "agent_mode": "off",
                "risk_only": True,
                "symbols": jobs.universe(settings) or None,
            }
        )
        return {"account_id": account_id, "portfolio_run_id": row["id"]}
    status, frozen = _cycle(jobs, "portfolio", account_id, day, settings)
    if status == "completed":
        return {"account_id": account_id, "portfolio_run_id": frozen["run_id"]}
    if frozen.get("run_id"):
        existing = service.detail(frozen["run_id"])
        booked = jobs.account("portfolio", account_id)["state"].get("last_run_id") == existing["id"]
        if existing["status"] == "finished" or booked:
            _save_cycle(jobs, "portfolio", account_id, day.isoformat(), "completed", frozen)
        if existing["status"] in {"running", "finished"} or booked:
            return {"account_id": account_id, "portfolio_run_id": existing["id"]}
    row = service.start(
        {
            "account_id": account_id,
            "market": frozen["market"],
            "mode": "paper",
            "agent_mode": "off",
            "symbols": frozen["symbols"],
        }
    )
    frozen["run_id"] = row["id"]
    _save_cycle(jobs, "portfolio", account_id, day.isoformat(), "pending", frozen)
    return {"account_id": account_id, "portfolio_run_id": frozen["run_id"]}
