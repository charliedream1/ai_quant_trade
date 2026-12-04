"""Validate model artifacts and protect each authoring job's browser scope."""

import json
from uuid import uuid4

import pytest
import yaml

from src.strategy.authoring import validate_response
from src.strategy.authoring_jobs import StrategyAuthoringJobs, _owner_hash
from src.strategy.composition.config import template


def test_graph_authoring_validates_the_artifact_before_offering_it():
    definition = template("rule_trend")
    payload = {"summary": "Trend following", "market": "CN", "definition": definition}
    result = validate_response(json.dumps(payload), "graph")
    assert result["status"] == "completed"
    assert yaml.safe_load(result["artifact"]) == definition
    definition["nodes"][0]["component"] = "unregistered"
    with pytest.raises(ValueError, match="incompatible"):
        validate_response(json.dumps(payload), "graph")


def test_authoring_questions_do_not_expose_an_unvalidated_artifact():
    result = validate_response('{"summary":"Missing market","questions":["Which market?"],"definition":{}}', "graph")
    assert result == {"status": "clarification", "summary": "Missing market\nWhich market?"}


def test_python_authoring_validates_supported_source_without_executing_it():
    source = """from src.strategy.strategy_base import StrategyBase


class TestStrategy(StrategyBase):
    def on_bar(self, bar):
        return []
"""
    assert validate_response(json.dumps({"summary": "Draft", "source": source}), "python")["artifact"] == source
    with pytest.raises(ValueError, match="StrategyBase"):
        validate_response(json.dumps({"summary": "Draft", "source": "import os\n" + source}), "python")


def test_authoring_jobs_isolate_browser_and_account(client):
    service = StrategyAuthoringJobs()
    owner, identifier = uuid4().hex, uuid4().hex
    service.store.save(
        {"run_id": identifier, "owner": _owner_hash(owner, "reader"), "status": "completed", "artifact": "draft"}
    )
    assert service.detail(identifier, owner, "reader")["artifact"] == "draft"
    with pytest.raises(ValueError, match="not found"):
        service.cancel(identifier, uuid4().hex, "reader")
    with pytest.raises(ValueError, match="not found"):
        service.detail(identifier, owner, "another-account")
