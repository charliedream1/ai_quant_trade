"""Independent raw-price replay; deliberately does not call engine accounting helpers."""

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

import numpy as np


def verify(result: dict, bundle: dict, cfg: dict, *, expected_infeasible=False) -> dict:
    capital = float(cfg["capital"])
    cash, positions, pending = capital, {}, []
    bars = {s: {r["date"]: r for r in rows} for s, rows in bundle["history"].items()}
    errors, cash_errors, receivable_curve = [], [], []
    checked = 0
    policy = result["metrics"]["execution_costs"]
    days = result["curve"]["dates"]
    for index, day in enumerate(days):
        still_pending = []
        for due, amount in pending:
            if due < day:
                cash += amount
            else:
                still_pending.append((due, amount))
        pending = still_pending
        for symbol in bars:
            for event in bars[symbol][day]["corporate_actions"]:
                amount = positions.get(symbol, 0) * event.get("net_cash_per_share", 0)
                if "pay_date" in event:
                    pending.append((event["pay_date"], amount))
                else:
                    cash += amount
        for order in result["orders"]:
            if order.get("time") != day or not order.get("quantity"):
                continue
            symbol, quantity = order["symbol"], order["quantity"]
            buy = order["side"] == "buy"
            assert index > 0, "A close signal cannot fill on its initial session"
            assert quantity % 100 == 0
            raw, tick = Decimal(str(bars[symbol][day]["open"])), Decimal(str(policy["tick_size"]))
            adjusted = raw * (1 + (1 if buy else -1) * Decimal(str(policy["slippage_rate"])))
            price = float((adjusted / tick).to_integral_value(rounding=ROUND_CEILING if buy else ROUND_FLOOR) * tick)
            assert abs(price - order["price"]) < 1e-8
            turnover = price * quantity
            stock = bundle["metadata"][symbol]["asset_type"] == "stock"
            rates = {
                "commission": cfg["commission"],
                "tax": 0.0005 if stock and not buy else 0,
                "transfer_fee": 0.00001 if stock else 0,
                "other_fee": 0,
            }
            fees = 0
            for key, rate in rates.items():
                amount = Decimal(str(turnover)) * Decimal(str(rate))
                if key == "commission" and stock:
                    amount = max(amount, Decimal(5))
                expected = float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                assert abs(order["costs"][key] - expected) < 1e-7, (key, order)
                fees += expected
            cash += (-1 if buy else 1) * turnover - fees
            positions[symbol] = positions.get(symbol, 0) + (quantity if buy else -quantity)
            assert positions[symbol] >= 0 and cash >= -1e-6
            checked += 1
        still_pending = []
        for due, amount in pending:
            if due <= day:
                cash += amount
            else:
                still_pending.append((due, amount))
        pending = still_pending
        receivable = sum(amount for _, amount in pending)
        nav = cash + receivable + sum(q * bars[s][day]["close"] for s, q in positions.items())
        errors.append(abs(nav - result["curve"]["equity"][index]))
        cash_errors.append(abs(cash - result["curve"]["cash"][index]))
        receivable_curve.append(receivable)
    assert max(errors) < 1e-5, max(errors)
    assert max(cash_errors) < 1e-5, max(cash_errors)
    assert {s: q for s, q in positions.items() if q} == result["account"]["positions"]
    equity = np.array(result["curve"]["equity"])
    peak = np.maximum.accumulate(np.r_[capital, equity])[1:]
    assert abs(float((equity / peak - 1).min()) - result["metrics"]["max_drawdown"]) < 1e-10
    assert abs(equity[-1] / capital - 1 - result["metrics"]["total_return"]) < 1e-10
    if expected_infeasible:
        assert result["decision_errors"] and all("infeasible" in error["error"] for error in result["decision_errors"])
    else:
        assert not result["decision_errors"]
    assert result["is_mock"] is False
    return {
        "checked_fills": checked,
        "sessions": len(days),
        "max_nav_error": max(errors),
        "max_cash_error": max(cash_errors),
        "final_receivable": receivable_curve[-1],
        "positive_receivable_sessions": sum(value > 0 for value in receivable_curve),
    }


def verify_benchmark(result: dict, bundle: dict, cfg: dict) -> float:
    """The documented reference reinvests gross income at the ex-date open, without costs."""
    rows = {s: {r["date"]: r for r in values} for s, values in bundle["history"].items()}
    first = result["curve"]["dates"][0]
    holdings = {s: cfg["capital"] / len(rows) / values[first]["close"] for s, values in rows.items()}
    errors = []
    for i, day in enumerate(result["curve"]["dates"]):
        if i:
            for symbol, values in rows.items():
                for event in values[day]["corporate_actions"]:
                    holdings[symbol] *= 1 + event["net_cash_per_share"] / values[day]["open"]
        nav = sum(q * rows[s][day]["close"] for s, q in holdings.items())
        errors.append(abs(nav - result["curve"]["benchmark"][i]))
    assert max(errors) < 1e-5
    return max(errors)


def verify_signals(events: list, bundle: dict, cfg: dict, plan: dict) -> int:
    count = 0
    nodes = {node["id"]: node for node in plan["nodes"]}
    for event in events:
        stage = event.get("data") or {}
        if event.get("kind") != "stage" or stage.get("status") != "completed":
            continue
        component = stage["component"]
        if component not in {"etf_momentum", "sector_breadth", "financial_score"}:
            continue
        params, day = nodes[stage["node"]]["params"], stage["as_of"]
        scores = {}
        for observation in stage["observations"]:
            symbol = observation["symbol"]
            rows = [r for r in bundle["history"][symbol] if r["date"] <= day]
            if component == "financial_score":
                eligible = [
                    r for r in bundle["metadata"][symbol]["financials"] if r["available_at"] <= day + "T15:30:00+08:00"
                ]
                record = max(eligible, key=lambda r: r["available_at"])
                assert record["available_at"] < day + "T00:00:00+08:00"
                assert record["published_at"] < cfg["start_date"] + "T00:00:00+08:00"
                assert record["id"] == observation["evidence"]["financial_id"]
                scores[symbol] = record["values"]
            else:
                closes = [float(rows[0]["close"])]
                for previous, current in zip(rows[:-1], rows[1:], strict=True):
                    dividend = sum(e.get("net_cash_per_share", 0) for e in current["corporate_actions"])
                    closes.append(closes[-1] * (current["close"] + dividend) / previous["close"])
                close = np.asarray(closes)
                if component == "etf_momentum":
                    returns = [close[-1] / close[-w - 1] - 1 for w in params["windows"]]
                    expected = float(np.average(returns, weights=params["weights"]))
                    trend = close[-1] / np.mean(close[-params["trend_window"] :]) - 1
                    status = "pass" if expected >= params["min_return"] and trend >= params["min_trend"] else "reject"
                    assert status == observation["status"]
                else:
                    expected = close[-1] / close[-params["window"] - 1] - 1
                assert abs(expected - observation["value"]) < 1e-9, (day, symbol, component)
            count += 1
        if component == "financial_score":
            contract = nodes[stage["node"]]["financial_contract"]
            for observation in stage["observations"]:
                symbol = observation["symbol"]
                expected = 0.0
                for metric, weight in contract["weights"].items():
                    values = {s: v[metric] * contract["metrics"][metric]["direction"] for s, v in scores.items()}
                    value = values[symbol]
                    rank = (
                        sum(v < value for v in values.values()) + (sum(v == value for v in values.values()) - 1) / 2
                    ) / (len(values) - 1)
                    expected += rank * weight
                assert abs(expected - observation["value"]) < 1e-10
    assert count > 0
    return count


def verify_fill_timing(events: list) -> int:
    last_signal = ""
    checked = 0
    for event in events:
        data = event.get("data") or {}
        if event["kind"] == "stage" and data.get("status") == "completed":
            last_signal = data["as_of"]
        if event["kind"] == "execution":
            for order in data["orders"]:
                if order.get("quantity", 0):
                    assert last_signal and last_signal < order["time"]
                    checked += 1
    return checked
