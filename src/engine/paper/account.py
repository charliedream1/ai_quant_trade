"""Paper account and order service."""

import json
from datetime import date, timedelta
from math import isfinite
from typing import Any

from src.core.exceptions import BusinessError, ErrorCode
from src.core.repository import Repository, json_loads
from src.core.timeutil import today_date, utc_now_iso
from src.data import DataSourceManager, current_market, normalize_market
from src.data.hong_kong import hk_symbol

from .execution import account_costs, account_day, fill_terms


class PaperAccountService:
    def __init__(self, repo: Repository | None = None, data: DataSourceManager | None = None) -> None:
        self.repo = repo or Repository()
        self.data = data or DataSourceManager()

    def list(self, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        result = self.repo.page("paper_accounts", page, page_size, order_by="id DESC")
        for item in result["items"]:
            item["account_id"] = item["id"]
        return result

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        cash = float(payload.get("initial_capital") or payload.get("initial_cash") or 1000000)
        market = normalize_market(payload.get("market") or getattr(self.data, "market", current_market()))
        costs = account_costs(market, payload.get("execution_costs"))
        row = self.repo.insert(
            "paper_accounts",
            {
                "name": payload["name"],
                "strategy_id": payload.get("strategy_id"),
                "initial_cash": cash,
                "current_cash": cash,
                "market": market,
                "currency": costs["currency"],
                "execution_costs": json.dumps(costs),
                "status": "运行中",
                "created_at": now,
                "updated_at": now,
            },
        )
        self._snapshot(row["id"])
        return self.get(row["id"])

    def get(self, account_id: int) -> dict[str, Any]:
        row = self.repo.get("paper_accounts", account_id)
        row["account_id"] = row["id"]
        return row

    def reset(self, account_id: int, initial_capital: float | None = None) -> dict[str, Any]:
        row = self.repo.get("paper_accounts", account_id)
        cash = float(initial_capital or row["initial_cash"])
        self.repo.db.execute("DELETE FROM paper_orders WHERE account_id = ?", (account_id,))
        self.repo.db.execute("DELETE FROM paper_positions WHERE account_id = ?", (account_id,))
        self.repo.db.execute("DELETE FROM paper_nav_history WHERE account_id = ?", (account_id,))
        self.repo.update(
            "paper_accounts", account_id, {"initial_cash": cash, "current_cash": cash, "updated_at": utc_now_iso()}
        )
        self._snapshot(account_id)
        return self.get(account_id)

    def overview(self, account_id: int) -> dict[str, Any]:
        account = self.get(account_id)
        positions = self.positions(account_id)
        market_value = sum(float(p["market_value"]) for p in positions)
        total_asset = float(account["current_cash"]) + market_value
        return {
            "account_id": account_id,
            "market": account["market"],
            "currency": account["currency"],
            "cash": account["current_cash"],
            "market_value": round(market_value, 2),
            "total_asset": round(total_asset, 2),
            "daily_pnl": round(total_asset - self._prior_asset(account), 2),
            "total_pnl": round(total_asset - float(account["initial_cash"]), 2),
            "net_value": round(total_asset / float(account["initial_cash"]), 4),
            "position_count": len(positions),
            "status": account["status"],
            "execution_costs": json_loads(account["execution_costs"], {}),
        }

    def order(self, account_id: int, payload: dict[str, Any], *, execution_key: str | None = None) -> dict[str, Any]:
        account = self.get(account_id)
        if execution_key and (prior := self._order_for_key(account_id, execution_key)):
            return prior
        symbol = payload["symbol"]
        if account["market"] == "HK":
            symbol = hk_symbol(symbol)
        side = str(payload.get("side") or payload.get("direction") or "buy").lower()
        if side not in ("buy", "sell", "买", "卖"):
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "委托方向非法")
        direction = "买" if side in ("buy", "买") else "卖"
        quantity = int(payload["quantity"])
        if quantity <= 0:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "委托数量必须大于 0")
        quote = self._data_for(account).stock_quote(symbol)
        if quote.get("is_stale"):
            raise BusinessError(
                ErrorCode.PAPER_ORDER_REJECTED,
                f"行情不可用于成交：{quote.get('stale_reason') or '报价未更新'}",
            )
        order_type = str(payload.get("order_type") or "market").lower()
        if order_type not in {"market", "limit", "市价", "限价"}:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "委托类型非法")
        is_market = order_type in {"market", "市价"}
        if not is_market and payload.get("price") in (None, "", 0):
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "限价委托必须填写委托价格")
        raw_price = quote["latest_price"] if is_market else payload["price"]
        price = float(raw_price)
        if not isfinite(price) or price <= 0:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "委托价格必须大于 0")
        if direction == "卖":
            position = self.repo.db.query_one(
                "SELECT * FROM paper_positions WHERE account_id = ? AND symbol = ?",
                (account_id, symbol),
            )
            if not position or self._available(account, position) < quantity:
                raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "可卖持仓不足")
        crossed = is_market or _limit_crossed(direction, price, float(quote["latest_price"]))
        terms = fill_terms(account, symbol, quote, quantity, direction == "买", None if is_market else price)
        fill_now = crossed and terms is not None
        if is_market and not fill_now:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "当前行情无法撮合市价委托")
        fill_price = terms[0] if fill_now and terms else price
        amount = fill_price * quantity
        fee = terms[1]["total"] if fill_now and terms else 0
        now = utc_now_iso()
        if direction == "买" and float(account["current_cash"]) < amount + fee:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "可用资金不足")
        with self.repo.db.transaction(immediate=True):
            if execution_key and (prior := self._order_for_key(account_id, execution_key)):
                return prior
            current = self.get(account_id)
            if (current["market"], current["execution_costs"]) != (account["market"], account["execution_costs"]):
                raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "账户市场或成交参数已更新，请重新提交")
            order = self.repo.insert(
                "paper_orders",
                {
                    "account_id": account_id,
                    "symbol": symbol,
                    "market": account["market"],
                    "direction": direction,
                    "order_type": "市价" if is_market else "限价",
                    "price": fill_price if is_market else price,
                    "quantity": quantity,
                    "filled_qty": 0,
                    "avg_price": None,
                    "status": "待撮合",
                    "created_at": now,
                    "updated_at": now,
                },
            )
            if fill_now and terms:
                order = (
                    self._fill_order(account_id, order, quote.get("name", symbol), terms[0], quantity, terms[1])
                    or order
                )
            if execution_key:
                self.repo.db.execute(
                    "INSERT INTO paper_order_keys(account_id,execution_key,order_id) VALUES(?,?,?)",
                    (account_id, execution_key, order["id"]),
                )
        order["order_id"] = order["id"]
        order["accepted_status"] = "accepted"
        order["match_note"] = "已成交" if fill_now else "限价未触发，委托进入待撮合"
        return order

    def _order_for_key(self, account_id: int, execution_key: str) -> dict[str, Any] | None:
        row = self.repo.db.query_one(
            "SELECT o.* FROM paper_order_keys k JOIN paper_orders o ON o.id=k.order_id "
            "WHERE k.account_id=? AND k.execution_key=?",
            (account_id, execution_key),
        )
        if row:
            row.update(order_id=row["id"], accepted_status="accepted", match_note=row["status"])
        return row

    def match_orders(self, account_id: int, *, revalue: bool = True) -> dict[str, Any]:
        account = self.get(account_id)
        policy = json_loads(account["execution_costs"], {})
        pending = self.repo.list(
            "paper_orders",
            where="account_id = ? AND status = ?",
            params=(account_id, "待撮合"),
            order_by="created_at ASC, id ASC",
            limit=100,
        )
        matched: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for order in pending:
            if policy and account_day(policy, order["created_at"]) < account_day(policy):
                self.repo.db.execute(
                    "UPDATE paper_orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
                    ("已过期", utc_now_iso(), order["id"], "待撮合"),
                )
                skipped.append({"order_id": order["id"], "reason": "当日委托已过期"})
                continue
            quote = self._data_for(account).stock_quote(order["symbol"])
            if quote.get("is_stale"):
                skipped.append({"order_id": order["id"], "reason": quote.get("stale_reason") or "行情未更新"})
                continue
            latest_price = float(quote["latest_price"])
            price = float(order["price"] or latest_price)
            if not _limit_crossed(str(order["direction"]), price, latest_price):
                skipped.append({"order_id": order["id"], "reason": "限价未触发"})
                continue
            quantity = int(order["quantity"]) - int(order.get("filled_qty") or 0)
            if quantity <= 0:
                continue
            try:
                terms = fill_terms(account, order["symbol"], quote, quantity, order["direction"] == "买", price)
            except BusinessError as exc:
                skipped.append({"order_id": order["id"], "reason": str(exc)})
                continue
            if terms is None:
                skipped.append({"order_id": order["id"], "reason": "当前报价或含滑点成交价不符合委托条件"})
                continue
            price, costs = terms
            amount, fee = price * quantity, costs["total"]
            if str(order["direction"]) == "买" and float(self.get(account_id)["current_cash"]) < amount + fee:
                skipped.append({"order_id": order["id"], "reason": "可用资金不足"})
                continue
            if str(order["direction"]) == "卖":
                position = self.repo.db.query_one(
                    "SELECT * FROM paper_positions WHERE account_id = ? AND symbol = ?",
                    (account_id, order["symbol"]),
                )
                if not position or self._available(account, position) < quantity:
                    skipped.append({"order_id": order["id"], "reason": "可卖持仓不足"})
                    continue
            filled = self._fill_order(account_id, order, quote.get("name", order["symbol"]), price, quantity, costs)
            if filled is not None:
                matched.append(filled)
        self._snapshot(account_id, revalue=revalue)
        remaining = self.repo.db.query_one(
            "SELECT COUNT(*) AS pending FROM paper_orders WHERE account_id = ? AND status = ?",
            (account_id, "待撮合"),
        )
        return {
            "account_id": account_id,
            "matched_count": len(matched),
            "pending_count": remaining["pending"] if remaining else 0,
            "matched_orders": [dict(item, order_id=item["id"]) for item in matched],
            "skipped": skipped,
        }

    def cancel(self, account_id: int, order_id: int) -> dict[str, Any]:
        with self.repo.db.transaction(immediate=True):
            order = self.repo.get("paper_orders", order_id)
            if order["account_id"] != account_id or order["status"] not in {"待撮合", "已撤销"}:
                raise BusinessError(ErrorCode.ORDER_STATE_ERROR, "委托状态不允许撤单")
            row = self.repo.update("paper_orders", order_id, {"status": "已撤销", "updated_at": utc_now_iso()})
        return {"order_id": row["id"], "status": "cancelled"}

    def orders(
        self,
        account_id: int,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        where = "account_id = ?"
        params: list[Any] = [account_id]
        if status:
            where += " AND status = ?"
            params.append(status)
        result = self.repo.page("paper_orders", page, page_size, where, params, order_by="created_at DESC")
        for item in result["items"]:
            item["order_id"] = item["id"]
        return result

    def fills(
        self,
        account_id: int,
        symbol: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        where = "account_id = ?"
        params: list[Any] = [account_id]
        if symbol:
            where += " AND symbol = ?"
            params.append(symbol)
        return self.repo.page("paper_trades", page, page_size, where, params, order_by="traded_at DESC")

    def positions(self, account_id: int):
        account = self.get(account_id)
        data = self._data_for(account)
        rows = self.repo.list(
            "paper_positions", where="account_id = ? AND quantity > 0", params=(account_id,), order_by="symbol ASC"
        )
        for row in rows:
            row["available_qty"] = self._available(account, row)
            try:
                quote = data.stock_quote(row["symbol"])
                price = float(quote["latest_price"])
                if quote.get("is_stale") or not isfinite(price) or price <= 0:
                    raise ValueError("Quote unavailable")
                row.update(
                    latest_price=price, market_value=round(price * int(row["quantity"]), 2), valuation_status="current"
                )
            except (BusinessError, OSError, RuntimeError, ValueError, TypeError, KeyError):
                row.update(latest_price=row["market_value"] / row["quantity"], valuation_status="last_recorded")
            row["float_pnl"] = round(row["market_value"] - float(row["avg_cost"]) * int(row["quantity"]), 2)
            row["float_pnl_pct"] = round(row["float_pnl"] / max(float(row["avg_cost"]) * int(row["quantity"]), 1), 4)
        return rows

    def equity_history(self, account_id: int):
        rows = self.repo.list(
            "paper_nav_history", where="account_id = ?", params=(account_id,), order_by="nav_date ASC"
        )
        return {
            "dates": [r["nav_date"] for r in rows],
            "net_values": [r["net_value"] for r in rows],
            "daily_returns": [r["daily_return"] or 0 for r in rows],
        }

    def _data_for(self, account):
        if account["market"] == getattr(self.data, "market", "CN"):
            return self.data
        return DataSourceManager(mode=getattr(self.data, "mode", None), market=account["market"])

    def _available(self, account, position):
        policy = json_loads(account["execution_costs"], {})
        if not policy.get("settlement_sessions"):
            return int(position["available_qty"])
        day = account_day(policy)
        purchases = self.repo.db.query(
            """SELECT quantity, traded_at FROM paper_trades
               WHERE account_id = ? AND symbol = ? AND direction = ? AND traded_at >= ?""",
            (account["id"], position["symbol"], "买", (date.fromisoformat(day) - timedelta(days=1)).isoformat()),
        )
        locked = sum(row["quantity"] for row in purchases if account_day(policy, row["traded_at"]) >= day)
        return max(0, int(position["quantity"]) - locked)

    def snapshot(self, account_id: int) -> dict[str, Any]:
        self._snapshot(account_id)
        return self.overview(account_id)

    def _apply_fill(
        self,
        account_id: int,
        symbol: str,
        name: str,
        direction: str,
        price: float,
        quantity: int,
        fee: float,
    ) -> None:
        account = self.get(account_id)
        pos = self.repo.db.query_one(
            "SELECT * FROM paper_positions WHERE account_id = ? AND symbol = ?", (account_id, symbol)
        )
        amount = price * quantity
        now = utc_now_iso()
        if direction == "买":
            new_cash = float(account["current_cash"]) - amount - fee
            if pos:
                old_qty = int(pos["quantity"])
                new_qty = old_qty + quantity
                avg_cost = (float(pos["avg_cost"]) * old_qty + amount) / new_qty
                self.repo.update(
                    "paper_positions",
                    pos["id"],
                    {
                        "quantity": new_qty,
                        "available_qty": new_qty,
                        "avg_cost": avg_cost,
                        "market_value": price * new_qty,
                        "updated_at": now,
                    },
                )
            else:
                self.repo.insert(
                    "paper_positions",
                    {
                        "account_id": account_id,
                        "symbol": symbol,
                        "name": name,
                        "quantity": quantity,
                        "available_qty": quantity,
                        "avg_cost": price,
                        "market_value": amount,
                        "updated_at": now,
                    },
                )
        else:
            if pos is None:
                raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "可卖持仓不足")
            new_cash = float(account["current_cash"]) + amount - fee
            new_qty = int(pos["quantity"]) - quantity
            self.repo.update(
                "paper_positions",
                pos["id"],
                {"quantity": new_qty, "available_qty": new_qty, "market_value": price * new_qty, "updated_at": now},
            )
        self.repo.update("paper_accounts", account_id, {"current_cash": new_cash, "updated_at": now})

    def _fill_order(
        self,
        account_id: int,
        order: dict[str, Any],
        name: str,
        price: float,
        quantity: int,
        costs: dict[str, float],
    ) -> dict[str, Any] | None:
        with self.repo.db.transaction(immediate=True):
            current = self.repo.get("paper_orders", int(order["id"]))
            if current["status"] != "待撮合":
                return None
            account = self.get(account_id)
            if order["direction"] == "买":
                if float(account["current_cash"]) < price * quantity + costs["total"]:
                    raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "可用资金不足")
            else:
                position = self.repo.db.query_one(
                    "SELECT * FROM paper_positions WHERE account_id = ? AND symbol = ?",
                    (account_id, order["symbol"]),
                )
                if not position or self._available(account, position) < quantity:
                    raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "可卖持仓不足")
            return self._record_fill(account_id, order, name, price, quantity, costs)

    def _record_fill(self, account_id, order, name, price, quantity, costs):
        now = utc_now_iso()
        fee = costs["total"]
        self.repo.insert(
            "paper_trades",
            {
                "account_id": account_id,
                "order_id": order["id"],
                "symbol": order["symbol"],
                "direction": order["direction"],
                "price": price,
                "quantity": quantity,
                "fee": fee,
                "execution_costs": json.dumps(costs),
                "traded_at": now,
            },
        )
        self._apply_fill(account_id, order["symbol"], name, order["direction"], price, quantity, fee)
        updated = self.repo.update(
            "paper_orders",
            int(order["id"]),
            {
                "filled_qty": int(order.get("filled_qty") or 0) + quantity,
                "avg_price": price,
                "status": "已成交",
                "updated_at": now,
            },
        )
        self._snapshot(account_id, revalue=False)
        return updated

    def _account_day(self, account):
        policy = json_loads(account["execution_costs"], {})
        return account_day(policy) if policy else today_date()

    def _prior_asset(self, account):
        previous = self.repo.db.scalar(
            "SELECT total_asset FROM paper_nav_history WHERE account_id=? AND nav_date<? ORDER BY nav_date DESC LIMIT 1",
            (account["id"], self._account_day(account)),
        )
        return float(previous if previous is not None else account["initial_cash"])

    def _snapshot(self, account_id: int, *, revalue: bool = True) -> None:
        marks = self.positions(account_id) if revalue else []
        with self.repo.db.transaction(immediate=True):
            for row in marks:
                if row["valuation_status"] == "current":
                    self.repo.db.execute(
                        "UPDATE paper_positions SET market_value=? WHERE id=? AND updated_at=? AND quantity=?",
                        (row["market_value"], row["id"], row["updated_at"], row["quantity"]),
                    )
            self._write_snapshot(self.get(account_id))

    def _write_snapshot(self, account):
        account_id = int(account["id"])
        market_value = float(
            self.repo.db.scalar(
                "SELECT COALESCE(SUM(market_value),0) FROM paper_positions WHERE account_id=? AND quantity>0",
                (account_id,),
            )
            or 0
        )
        total = float(account["current_cash"]) + market_value
        prior = self._prior_asset(account)
        self.repo.db.execute(
            """INSERT OR REPLACE INTO paper_nav_history
               (account_id, nav_date, total_asset, cash, market_value, net_value, daily_return, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                account_id,
                self._account_day(account),
                round(total, 2),
                account["current_cash"],
                round(market_value, 2),
                round(total / float(account["initial_cash"]), 4),
                total / prior - 1 if prior else 0.0,
                utc_now_iso(),
            ),
        )


def _limit_crossed(direction: str, limit_price: float, latest_price: float) -> bool:
    if direction == "买":
        return limit_price >= latest_price
    return limit_price <= latest_price
