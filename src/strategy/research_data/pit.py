"""Resolve records by availability and effective period without backdating revisions."""

from copy import deepcopy
from datetime import datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from .config import research_config


def timestamp(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Evidence timestamps must be ISO timestamps with a timezone") from None
    if result.tzinfo is None:
        raise ValueError("Evidence timestamps require a timezone")
    return result


def cutoff(day: str, *, opening=False) -> datetime:
    cfg = research_config()["defaults"]
    return datetime.combine(
        datetime.fromisoformat(day).date(),
        time.fromisoformat(cfg["open_time" if opening else "decision_time"]),
        ZoneInfo(cfg["timezone"]),
    )


def latest(records: list, day: str, *, opening=False) -> dict | None:
    end = cutoff(day, opening=opening)
    eligible = [
        r
        for r in records
        if timestamp(r["available_at"]) <= end
        and str(r.get("effective_from") or r.get("report_period") or r.get("date") or "") <= day
        and (not r.get("effective_to") or day < r["effective_to"])
    ]
    return (
        max(
            eligible,
            key=lambda r: (
                str(r.get("effective_from") or r.get("report_period") or r.get("date") or ""),
                timestamp(r["available_at"]),
            ),
        )
        if eligible
        else None
    )


def resolve_metadata(metadata: dict[str, Any], day: str) -> dict:
    result = {}
    for symbol, original in metadata.items():
        if str(original.get("available_at") or "9999")[:10] > day:
            continue
        if (
            any(field in original for field in ("sector_history", "financials", "benchmark_weights"))
            and "T" in str(original.get("available_at", ""))
            and timestamp(original["available_at"]) > cutoff(day)
        ):
            continue
        if original.get("listed_at", "") > day or original.get("delisted_at") and day >= original["delisted_at"]:
            continue
        value = deepcopy(dict(original))
        if value.get("classification_available_at") and timestamp(value["classification_available_at"]) > cutoff(day):
            value.pop("asset_class", None)
        for field, target in (
            ("sector_history", "sector_record"),
            ("financials", "financial"),
            ("benchmark_weights", "benchmark"),
        ):
            if field in original:
                chosen = deepcopy(latest(original[field], day))
                value.pop(field, None)
                value[target] = chosen
                if field == "sector_history":
                    value.pop("sector", None)
                    if chosen:
                        value["sector"] = chosen["sector"]
        result[symbol] = value
    return result
