"""Synthetic prices and separately declared dated research observations."""

from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
import yaml

from src.strategy.research_data.store import ResearchDataStore

FIXTURE = yaml.safe_load(Path(__file__).with_name("fixtures").joinpath("research.yaml").read_text(encoding="utf-8"))


@pytest.fixture()
def research_bundle():
    cfg = FIXTURE
    days = []
    day = date.fromisoformat(cfg["first_date"])
    while len(days) < cfg["sessions"]:
        if day.weekday() < 5:
            days.append(day.isoformat())
        day += timedelta(days=1)
    bundle = {
        "market": "CN",
        "source": cfg["source"],
        "is_mock": True,
        "price_basis": "raw",
        "history": {},
        "metadata": {},
        "cash_rates": [
            {"date": days[0], "annual_rate": 0.02, "source": cfg["source"], "available_at": cfg["available_at"]}
        ],
    }
    for index, (symbol, description) in enumerate(cfg["symbols"].items()):
        prices = []
        price = cfg["price"]["initial"]
        for i, stamp in enumerate(days):
            price *= (
                1
                + cfg["price"]["growth"] * (index + 1) / 3
                + cfg["price"]["amplitude"] * np.sin(i / (index + 2) + index)
            )
            prices.append(
                {
                    "date": stamp,
                    "open": price,
                    "close": price,
                    "high": price * (1 + cfg["price"]["spread"]),
                    "low": price * (1 - cfg["price"]["spread"]),
                    "volume": cfg["price"]["volume"],
                    "amount": price * cfg["price"]["volume"],
                    "corporate_actions": [],
                    "trading_status": {
                        "suspended": False,
                        "tradable": True,
                        "limit_up": False,
                        "limit_down": False,
                        "available_at": stamp + "T08:00:00+08:00",
                    },
                }
            )
        bundle["history"][symbol] = prices
        meta = {
            "asset_class": description["asset_class"],
            "asset_type": description["asset_type"],
            "source": cfg["source"],
            "available_at": cfg["available_at"],
            "listed_at": "2020-01-01",
            "lot_size": 100,
            "tick_size": 0.01,
            "settlement_sessions": 1,
            "sector_history": [
                {
                    "effective_from": "2020-01-01",
                    "sector": description["sector"],
                    "source": cfg["source"],
                    "available_at": cfg["available_at"],
                }
            ],
        }
        if symbol in cfg["financials"]:
            meta["financials"] = [
                {
                    "id": "fixture-" + symbol,
                    "report_period": cfg["report_period"],
                    "published_at": cfg["published_at"],
                    "vintage_at": cfg["published_at"],
                    "available_at": cfg["available_at"],
                    "source": cfg["source"],
                    "historical_pit_eligible": True,
                    "currency": "CNY",
                    "unit": "ratio",
                    "values": deepcopy(cfg["financials"][symbol]),
                }
            ]
            meta["benchmark_weights"] = [
                {
                    "effective_from": days[0],
                    "available_at": cfg["available_at"],
                    "source": cfg["source"],
                    "benchmark_id": cfg["benchmark"],
                    "weight": description["weight"],
                    "beta": description["beta"],
                    "size_exposure": description["size_exposure"],
                }
            ]
        bundle["metadata"][symbol] = meta
    return bundle


@pytest.fixture()
def imported_research(client, research_bundle):
    return ResearchDataStore().import_bundle(research_bundle)
