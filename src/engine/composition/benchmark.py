"""Transparent theoretical total-return reference with declared benchmark weights."""

from copy import deepcopy
from datetime import date
from typing import Any

from src.strategy.research_data.config import research_config
from src.strategy.research_data.pit import latest, resolve_metadata

from .corporate_actions import eligible_actions


class BenchmarkLedger:
    def __init__(self, capital: float, snapshot: dict, benchmark_id: str, state=None):
        self.snapshot, self.benchmark_id = snapshot, benchmark_id
        self.state: dict[str, Any] = (
            deepcopy(state)
            if state
            else {
                "cash": capital,
                "positions": {},
                "prices": {},
                "last_day": "",
                "pending": None,
                "applied": [],
                "income": 0.0,
                "last_target": {},
            }
        )
        self.capital = capital

    def value(self):
        return self.state["cash"] + sum(q * self.state["prices"][s] for s, q in self.state["positions"].items())

    def step(self, day: str, opens: dict) -> float:
        value = self.state
        previous = value["last_day"]
        if previous and day <= previous:
            raise ValueError("Benchmark sessions must advance exactly once")
        rate = latest(self.snapshot.get("cash_rates", []), previous) if previous else None
        if rate:
            income = (
                value["cash"]
                * rate["annual_rate"]
                * (date.fromisoformat(day) - date.fromisoformat(previous)).days
                / research_config()["defaults"]["annual_days"]
            )
            value["cash"] += income
            value["income"] += income
        for symbol, event in eligible_actions(opens, day):
            key = symbol + ":" + event["id"]
            if key in value["applied"]:
                continue
            quantity = value["positions"].get(symbol, 0)
            income = quantity * event.get("net_cash_per_share", 0)
            value["income"] += income
            if symbol in value["positions"]:
                value["positions"][symbol] *= event.get("ratio", 1)
                if income:
                    value["positions"][symbol] += income / float(opens[symbol]["open"])
            else:
                value["cash"] += income
            value["applied"].append(key)
        value["prices"].update({s: float(row["open"]) for s, row in opens.items()})
        if value["pending"] is not None:
            if set(value["pending"]) - set(opens):
                raise ValueError("Benchmark reconstitution requires simultaneous constituent prices")
            nav = self.value()
            value["positions"] = {s: nav * w / float(opens[s]["open"]) for s, w in value["pending"].items()}
            value["cash"] = nav * (1 - sum(value["pending"].values()))
            value["pending"] = None
        value["prices"].update({s: float(row["close"]) for s, row in opens.items()})
        metadata = resolve_metadata(self.snapshot["metadata"], day)
        if self.benchmark_id:
            weights = {
                s: float(m["benchmark"]["weight"])
                for s, m in metadata.items()
                if m.get("benchmark") and m["benchmark"]["benchmark_id"] == self.benchmark_id
            }
            if abs(sum(weights.values()) - 1) > research_config()["limits"]["epsilon"]:
                raise ValueError("A complete dated benchmark is unavailable for this session")
            revision = {
                s: [metadata[s]["benchmark"].get("effective_from"), metadata[s]["benchmark"]["available_at"]]
                for s in weights
            }
        else:
            names = sorted(s for s in self.snapshot["history"] if s in metadata and s in opens)
            if not names:
                raise ValueError("Benchmark requires at least one eligible priced instrument")
            weights = {s: 1 / len(names) for s in names}
        if not previous:
            value["positions"] = {s: self.capital * w / float(opens[s]["close"]) for s, w in weights.items()}
            value["cash"] = self.capital * (1 - sum(weights.values()))
        elif self.benchmark_id and (weights != value["last_target"] or revision != value.get("last_revision")):
            value["pending"] = weights
        if self.benchmark_id:
            value["last_revision"] = revision
        value["last_target"] = weights
        value["last_day"] = day
        return self.value()
