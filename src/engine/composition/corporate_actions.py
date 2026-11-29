"""Cash distributions, splits and interest are economic flows, not market trades."""

from copy import deepcopy
from datetime import date

from src.strategy.composition.contracts import Frame
from src.strategy.research_data.config import research_config
from src.strategy.research_data.pit import cutoff, latest, timestamp


def eligible_actions(opens: dict, day: str) -> list[tuple[str, dict]]:
    return [
        (symbol, event)
        for symbol, row in opens.items()
        for event in row.get("corporate_actions", [])
        if timestamp(event["available_at"]) <= cutoff(day, opening=True)
    ]


def apply_actions(book, opens: dict, day: str, tree) -> list[dict]:
    records = []
    for name, sleeve in book.sleeves.items():
        pending = []
        for due in sleeve.state.get("receivables", []):
            if due["pay_date"] < day:
                sleeve.state["cash"] += due["amount"]
                records.append({**due, "type": "dividend_payment", "date": day, "sleeve": name})
            else:
                pending.append(due)
        sleeve.state["receivables"] = pending
    for symbol, event in eligible_actions(opens, day):
        if event["type"] == "split" and symbol + ":" + event["id"] not in book.applied_events:
            lots = [lot for sleeve in book.sleeves.values() for lot in sleeve.state["lots"].get(symbol, [])]
            if any(
                abs(lot["quantity"] * event["ratio"] - round(lot["quantity"] * event["ratio"]))
                > research_config()["limits"]["epsilon"]
                for lot in lots
            ):
                raise ValueError("Fractional split entitlements need a cash-in-lieu policy")
    for symbol, event in eligible_actions(opens, day):
        key = symbol + ":" + event["id"]
        if key in book.applied_events:
            continue
        ratio = event.get("ratio", 1)
        cash = event.get("net_cash_per_share", 0)
        for name, sleeve in book.sleeves.items():
            lots = sleeve.state["lots"].get(symbol, [])
            quantity = sum(lot["quantity"] for lot in lots)
            for lot in lots:
                lot["risk_price"] = max(
                    research_config()["limits"]["epsilon"], (lot.get("risk_price", lot["price"]) - cash) / ratio
                )
                if event["type"] == "split":
                    lot["quantity"] = round(lot["quantity"] * ratio)
                    lot["price"] /= ratio
            amount = quantity * cash
            pay_date = event.get("pay_date", day)
            if amount and "pay_date" in event:
                sleeve.state["receivables"].append(
                    {"id": event["id"], "symbol": symbol, "pay_date": pay_date, "amount": amount}
                )
            else:
                sleeve.state["cash"] += amount
            if quantity:
                records.append(
                    {
                        "type": event["type"],
                        "date": day,
                        "id": event["id"],
                        "symbol": symbol,
                        "sleeve": name,
                        "quantity_before": quantity,
                        "cash_income": amount,
                        "pay_date": pay_date,
                        "ratio": ratio,
                    }
                )
        _adjust_peaks(tree, symbol, ratio, cash)
        if symbol in book.prices:
            book.prices[symbol] = max(research_config()["limits"]["epsilon"], (book.prices[symbol] - cash) / ratio)
        book.applied_events.add(key)
    return records


def settle_close_payments(book, day: str) -> list[dict]:
    """A date without an intraday timestamp becomes spendable after that session."""
    records = []
    for name, sleeve in book.sleeves.items():
        pending = []
        for due in sleeve.state.get("receivables", []):
            if due["pay_date"] <= day:
                sleeve.state["cash"] += due["amount"]
                records.append({**due, "type": "dividend_payment", "date": day, "sleeve": name})
            else:
                pending.append(due)
        sleeve.state["receivables"] = pending
    return records


def _adjust_peaks(tree, symbol, ratio, cash):
    peaks = tree.risk.state["price_peaks"]
    if symbol in peaks:
        peaks[symbol] = max(research_config()["limits"]["epsilon"], (peaks[symbol] - cash) / ratio)
    for child in tree.children:
        _adjust_peaks(child, symbol, ratio, cash)


def cash_interest(book, rates: list, previous: str, day: str) -> dict | None:
    if not previous:
        return None
    rate = latest(rates, previous)
    if not rate:
        return None
    days = (date.fromisoformat(day) - date.fromisoformat(previous)).days
    fraction = rate["annual_rate"] * days / research_config()["defaults"]["annual_days"]
    amount = book.reserve * fraction
    book.reserve += amount
    for sleeve in book.sleeves.values():
        income = sleeve.cash * fraction
        sleeve.state["cash"] += income
        amount += income
    return {
        "type": "cash_interest",
        "date": day,
        "amount": amount,
        "annual_rate": rate["annual_rate"],
        "days": days,
        "source": rate["source"],
    }


def preopen_frame(frame: Frame, opens: dict, day: str) -> Frame:
    history = {symbol: [dict(row) for row in rows] for symbol, rows in frame.history.items()}
    for symbol, event in eligible_actions(opens, day):
        for row in history.get(symbol, []):
            for key in research_config()["defaults"]["price_keys"]:
                if key in row:
                    row[key] = max(
                        research_config()["limits"]["epsilon"],
                        (row[key] - event.get("net_cash_per_share", 0)) / event.get("ratio", 1),
                    )
    return Frame(frame.as_of, {s: tuple(rows) for s, rows in history.items()}, frame.metadata, deepcopy(frame.account))
