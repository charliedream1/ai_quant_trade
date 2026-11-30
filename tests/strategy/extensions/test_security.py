"""Bounded research uploads and mandatory source/accounting contracts."""

from copy import deepcopy

import pytest

from src.core.config import PROJECT_ROOT
from src.frontend.services import FrontendService


@pytest.mark.parametrize(
    "mutation",
    ["foreign_market", "missing_time", "mixed_action", "identity_type", "duplicate_event", "outside_listing"],
)
def test_malformed_evidence_returns_business_error(client, research_bundle, mutation):
    if mutation == "foreign_market":
        research_bundle["market"] = "US"
    elif mutation == "missing_time":
        research_bundle["metadata"]["510300"].pop("available_at")
    elif mutation == "outside_listing":
        research_bundle["metadata"]["510300"]["listed_at"] = "2025-01-01"
    else:
        row = research_bundle["history"]["510300"][10]
        event = {
            "id": "test",
            "type": "split",
            "ratio": 2,
            "source": "fixture",
            "available_at": row["date"] + "T08:00:00+08:00",
        }
        if mutation == "mixed_action":
            event["net_cash_per_share"] = 2
        elif mutation == "identity_type":
            event["id"] = ["invalid"]
        row["corporate_actions"] = [event]
        if mutation == "duplicate_event":
            research_bundle["history"]["510300"][11]["corporate_actions"] = [deepcopy(event)]
    response = client.post("/api/v1/strategy-research/snapshots", json={"bundle": research_bundle})
    assert response.json()["code"] != 0
    assert "Traceback" not in response.text


def test_research_inspection_rejects_traversal(client):
    response = client.get("/api/v1/strategy-research/snapshots/invalid")
    assert response.json()["code"] != 0


def test_history_upload_refuses_paths_outside_project(client):
    with pytest.raises(ValueError, match="project-managed"):
        FrontendService().pipeline_research_import(str(PROJECT_ROOT.parent / "outside-project" / "private.json"))
