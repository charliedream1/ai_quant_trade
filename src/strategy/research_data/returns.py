"""Causal total-return signal histories, separate from raw execution prices."""

from copy import deepcopy

from .config import research_config
from .pit import cutoff, timestamp


def adjusted_history(rows: list[dict], as_of: str) -> list[dict]:
    accepted = [deepcopy(row) for row in rows if str(row.get("date") or row.get("timestamp"))[:10] <= as_of]
    accepted.sort(key=lambda row: str(row.get("date") or row.get("timestamp")))
    factor = 1.0
    volume_factor = 1.0
    keys = research_config()["defaults"]["price_keys"]
    for row in reversed(accepted):
        raw_close = float(row["close"])
        if "volume" in row:
            row["volume"] = float(row["volume"]) * volume_factor
        for key in keys:
            if key in row:
                row[key] = float(row[key]) * factor
        events = row.get("corporate_actions") or []
        for event in events:
            if timestamp(event["available_at"]) > cutoff(as_of):
                continue
            if event["type"] == "split":
                factor /= event["ratio"]
                volume_factor *= event["ratio"]
            elif event["type"] == "cash_dividend":
                factor *= raw_close / (raw_close + event["net_cash_per_share"])
    return accepted
