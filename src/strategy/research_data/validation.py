"""Validate public or imported research evidence before it reaches a strategy."""

import math
import re
from copy import deepcopy
from datetime import date

from src.core.network_policy import validate_url

from .config import research_config
from .pit import cutoff, timestamp


def finite(value, *, nonnegative=False) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or nonnegative
        and value < 0
    ):
        raise ValueError("Research values must be finite numbers with the declared sign")
    return float(value)


def source_record(record: dict) -> None:
    if (
        not isinstance(record, dict)
        or not isinstance(record.get("source"), str)
        or not record["source"].strip()
        or len(record["source"]) > research_config()["limits"]["max_source_chars"]
    ):
        raise ValueError("Evidence requires a bounded source description")
    timestamp(record["available_at"])
    if record.get("url"):
        validate_url(record["url"])
    for field in ("effective_from", "effective_to", "report_period", "date"):
        if record.get(field):
            date.fromisoformat(record[field])
    if (
        record.get("effective_from")
        and record.get("effective_to")
        and record["effective_to"] <= record["effective_from"]
    ):
        raise ValueError("Evidence effective interval is empty")


def validate_metadata(meta: dict) -> dict:
    result = deepcopy(meta)
    result["_research_contract"] = 1
    source_record(result)
    date.fromisoformat(result["listed_at"])
    if result.get("delisted_at"):
        date.fromisoformat(result["delisted_at"])
    for field in ("lot_size", "settlement_sessions"):
        if type(result.get(field)) is not int or result[field] < (1 if field == "lot_size" else 0):
            raise ValueError("Instrument lot and settlement rules are required")
    if finite(result.get("tick_size")) <= 0 or not result.get("asset_class"):
        raise ValueError("Instrument tick size and asset class are required")
    for group in ("sector_history", "financials", "benchmark_weights"):
        records = result.get(group, [])
        if not isinstance(records, list) or len(records) > research_config()["limits"]["max_records"]:
            raise ValueError("Too many dated research records")
        identities = set()
        for row in records:
            source_record(row)
            identity = (row.get("effective_from") or row.get("report_period"), row["available_at"])
            if identity in identities:
                raise ValueError("Ambiguous duplicate research revisions")
            identities.add(identity)
            if group == "sector_history" and (not row.get("sector") or not row.get("effective_from")):
                raise ValueError("Sector history needs its effective date and category")
            if group == "benchmark_weights":
                if not row.get("benchmark_id") or not row.get("effective_from") or not 0 <= finite(row["weight"]) <= 1:
                    raise ValueError("Benchmark weights need identity, effective dates and fractional weights")
                for field in ("beta", "size_exposure"):
                    finite(row[field])
            if group == "financials":
                if not row.get("id"):
                    raise ValueError("Financial evidence needs a stable observation identifier")
                if result.get("asset_type") != "stock":
                    raise ValueError("Corporate financial factors apply to explicitly identified stocks")
                if (
                    row.get("historical_pit_eligible") is not True
                    or row.get("currency") != "CNY"
                    or row.get("unit") != "ratio"
                ):
                    raise ValueError(
                        "Historical financial factors require explicit PIT eligibility, CNY and fractional ratios"
                    )
                if not row.get("report_period") or not row.get("vintage_at") or not row.get("published_at"):
                    raise ValueError("Financial data needs reporting, publication and original vintage evidence")
                if not timestamp(row["published_at"]) <= timestamp(row["vintage_at"]) <= timestamp(row["available_at"]):
                    raise ValueError("Financial evidence has inconsistent publication/vintage/availability times")
                if row["report_period"] > timestamp(row["published_at"]).date().isoformat():
                    raise ValueError("Financial reporting period follows publication")
                if not isinstance(row.get("values"), dict) or set(row["values"]) - set(
                    research_config()["financial_metrics"]
                ):
                    raise ValueError("Financial metric names must be registered")
                for value in row["values"].values():
                    if value is not None:
                        finite(value)
    return result


def validate_actions(row: dict) -> None:
    actions = row.get("corporate_actions", [])
    if not isinstance(actions, list) or len(actions) > 1:
        raise ValueError("At most one unambiguous corporate action per security/session is supported")
    for event in actions:
        source_record(event)
        if (
            not isinstance(event.get("id"), str)
            or not event["id"]
            or event.get("type") not in {"cash_dividend", "split"}
        ):
            raise ValueError("Unsupported corporate action identity or type")
        if timestamp(event["available_at"]) > cutoff(row["date"], opening=True):
            raise ValueError("Corporate action evidence must be available before the ex-date open")
        field = "ratio" if event["type"] == "split" else "net_cash_per_share"
        allowed = {"id", "type", "source", "url", "available_at", field}
        if event["type"] == "cash_dividend":
            allowed.add("pay_date")
            if "pay_date" in event:
                if (
                    not isinstance(event["pay_date"], str)
                    or date.fromisoformat(event["pay_date"]).isoformat() != event["pay_date"]
                    or date.fromisoformat(event["pay_date"]) < date.fromisoformat(row["date"])
                ):
                    raise ValueError("Dividend payment must be a valid date on or after entitlement")
        if set(event) - allowed:
            raise ValueError("Ambiguous or unregistered corporate-action fields")
        if finite(event[field]) <= 0:
            raise ValueError("Corporate action amounts must be positive")


def _validate_bundle(payload: dict) -> dict:
    cfg = research_config()["limits"]
    if not isinstance(payload, dict) or payload.get("market") != "CN" or payload.get("price_basis") != "raw":
        raise ValueError("The initial dated research contract supports CN/CNY raw execution prices")
    if (
        type(payload.get("is_mock")) is not bool
        or not isinstance(payload.get("source"), str)
        or not payload["source"].strip()
    ):
        raise ValueError("Research imports require source and explicit simulation status")
    history, metadata = payload.get("history"), payload.get("metadata")
    if (
        not isinstance(history, dict)
        or not 1 <= len(history) <= cfg["max_symbols"]
        or not isinstance(metadata, dict)
        or set(metadata) != set(history)
    ):
        raise ValueError("Research histories and instrument metadata must cover exactly the same bounded universe")
    result = deepcopy(payload)
    total = 0
    for symbol, rows in result["history"].items():
        if (
            not re.fullmatch(r"[A-Za-z0-9._-]{1,20}", symbol)
            or not isinstance(rows, list)
            or not 1 <= len(rows) <= cfg["max_bars"]
        ):
            raise ValueError("Invalid security or historical row count")
        total += len(rows)
        seen, events = set(), set()
        for row in rows:
            stamp = date.fromisoformat(row["date"]).isoformat()
            if stamp in seen or stamp > date.today().isoformat():
                raise ValueError("Duplicate or future market session")
            seen.add(stamp)
            instrument = metadata[symbol]
            if stamp < instrument["listed_at"] or instrument.get("delisted_at") and stamp >= instrument["delisted_at"]:
                raise ValueError("History outside the declared listing lifetime cannot be traded")
            for key in research_config()["defaults"]["price_keys"]:
                if finite(row[key]) <= 0:
                    raise ValueError("Raw OHLC prices must be positive")
            finite(row["volume"], nonnegative=True)
            if (
                row["low"] > min(row["open"], row["close"])
                or row["high"] < max(row["open"], row["close"])
                or row["low"] > row["high"]
            ):
                raise ValueError("Inconsistent OHLC range")
            if "corporate_actions" not in row:
                raise ValueError("Corporate-action coverage must be explicit, including an empty list")
            validate_actions(row)
            for event in row["corporate_actions"]:
                if event["id"] in events:
                    raise ValueError("Duplicate corporate action identity")
                events.add(event["id"])
        rows.sort(key=lambda row: row["date"])
        result["metadata"][symbol] = validate_metadata(metadata[symbol])
    if total > cfg["max_total_bars"]:
        raise ValueError("Research import exceeds total history budget")
    rates = result.get("cash_rates", [])
    if not isinstance(rates, list) or len(rates) > cfg["max_records"]:
        raise ValueError("Invalid cash-rate evidence")
    for rate in rates:
        source_record(rate)
        if not rate.get("date") or not 0 <= finite(rate["annual_rate"]) <= 1:
            raise ValueError("Cash interest requires dated fractional annual rates")
    result.setdefault("cash_rates", [])
    return result


def validate_bundle(payload: dict) -> dict:
    try:
        return _validate_bundle(payload)
    except (KeyError, TypeError, AttributeError, OverflowError):
        raise ValueError("Research data contains missing fields or invalid value types") from None
