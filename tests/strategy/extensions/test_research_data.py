"""Causal observations, source integrity and explicit failure boundaries."""

from copy import deepcopy

import pytest

from src.engine.composition.data import load_snapshot
from src.strategy.components import institutional
from src.strategy.components.institutional import evaluate
from src.strategy.composition.config import template
from src.strategy.composition.contracts import Frame
from src.strategy.composition.validation import compile_plan
from src.strategy.research_data import config as policy_module
from src.strategy.research_data.config import research_config
from src.strategy.research_data.pit import resolve_metadata
from src.strategy.research_data.store import ResearchDataStore
from src.strategy.research_data.validation import validate_bundle


def test_import_roundtrip_preserves_long_histories(imported_research):
    assert imported_research["is_mock"] is True
    assert len(imported_research["symbols"]) == 7
    assert set(imported_research["bars"].values()) == {190}
    assert ResearchDataStore().describe(imported_research["snapshot_id"]) == imported_research


def test_future_revisions_and_effective_sector_changes(research_bundle):
    meta = research_bundle["metadata"]["600519"]
    future = deepcopy(meta["financials"][0])
    future.update(id="future", available_at="2024-09-01T16:00:00+08:00")
    future["values"]["roe"] = 99
    meta["financials"].append(future)
    meta["sector_history"].append(
        {
            "effective_from": "2024-06-01",
            "sector": "changed",
            "source": "fixture",
            "available_at": "2024-05-31T10:00:00+08:00",
        }
    )
    early = resolve_metadata({"600519": meta}, "2024-05-31")["600519"]
    late = resolve_metadata({"600519": meta}, "2024-06-03")["600519"]
    assert early["sector"] == "consumer" and late["sector"] == "changed"
    assert late["financial"]["values"]["roe"] == 0.22


@pytest.mark.parametrize(
    "mutation", ["revision", "currency", "unit", "missing_source", "future_price", "duplicate", "action_future"]
)
def test_research_invalid_inputs_fail_closed(research_bundle, mutation):
    m = research_bundle["metadata"]["600519"]
    row = research_bundle["history"]["600519"][0]
    if mutation == "revision":
        m["financials"][0]["historical_pit_eligible"] = False
    elif mutation == "currency":
        m["financials"][0]["currency"] = "USD"
    elif mutation == "unit":
        m["financials"][0]["unit"] = "percent"
    elif mutation == "missing_source":
        m["financials"][0]["source"] = ""
    elif mutation == "future_price":
        row["date"] = "2099-01-01"
    elif mutation == "duplicate":
        research_bundle["history"]["600519"].append(deepcopy(row))
    else:
        row["corporate_actions"] = [
            {
                "id": "late",
                "type": "split",
                "ratio": 2,
                "source": "fixture",
                "available_at": row["date"] + "T16:00:00+08:00",
            }
        ]
    with pytest.raises(ValueError):
        validate_bundle(research_bundle)


def test_raw_execution_prices_are_not_changed_by_signal_adjustment(research_bundle):
    rows = research_bundle["history"]["600519"][:2]
    rows[0].update(open=100, high=100, low=100, close=100)
    rows[1].update(open=50, high=50, low=50, close=50)
    rows[1]["corporate_actions"] = [
        {
            "id": "split",
            "type": "split",
            "ratio": 2,
            "source": "fixture",
            "available_at": rows[1]["date"] + "T08:00:00+08:00",
        }
    ]
    before = Frame.create(rows[0]["date"], {"600519": rows})
    after = Frame.create(rows[1]["date"], {"600519": rows})
    assert before.history["600519"][0]["close"] == 100
    assert [r["close"] for r in after.history["600519"]] == [50, 50]
    assert rows[0]["close"] == 100


@pytest.mark.parametrize("pay_date", [None, "", "not-a-date", "2020-01-01", "20250106"])
def test_invalid_dividend_payment_date_is_rejected(research_bundle, pay_date):
    row = research_bundle["history"]["510300"][0]
    row["corporate_actions"] = [
        {
            "id": "invalid-payment",
            "type": "cash_dividend",
            "net_cash_per_share": 1,
            "pay_date": pay_date,
            "source": "fixture",
            "available_at": row["date"] + "T08:00:00+08:00",
        }
    ]
    with pytest.raises(ValueError):
        validate_bundle(research_bundle)


def test_published_financial_definition_does_not_follow_config_edits(research_bundle, monkeypatch):

    names = ["600519", "000858", "000001"]
    history = {s: research_bundle["history"][s] for s in names}
    frame = Frame.create(history[names[0]][-1]["date"], history, research_bundle["metadata"])
    plan = compile_plan(template("financial_quality"))
    node = next(n for n in plan["nodes"] if n["component"] == "financial_score")
    before = evaluate("financial_score", names, frame, node["params"], node["financial_contract"])
    changed = deepcopy(research_config())
    changed["styles"]["quality"] = {"roe": 1.0}
    changed["financial_metrics"]["roe"]["direction"] = -1
    monkeypatch.setattr(institutional, "research_config", lambda: changed)
    after = evaluate("financial_score", names, frame, node["params"], node["financial_contract"])
    fresh = evaluate("financial_score", names, frame, node["params"])
    assert {s: r.value for s, r in before.items()} == {s: r.value for s, r in after.items()}
    assert fresh["600519"].value < before["600519"].value


def test_changed_research_timing_requires_explicit_reimport(imported_research, monkeypatch):

    changed = deepcopy(research_config())
    changed["defaults"]["decision_time"] = "16:00:00"
    monkeypatch.setattr(policy_module, "research_config", lambda: changed)
    with pytest.raises(ValueError, match="policy changed"):
        load_snapshot(
            {"snapshot_id": imported_research["snapshot_id"]},
            compile_plan(template("financial_quality")),
            lambda *args: None,
        )
