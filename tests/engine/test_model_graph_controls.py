"""Process isolation, request boundaries and evidence visibility regression checks."""

import copy
import sys
from datetime import date, timedelta
from pathlib import Path
from threading import Event
from time import monotonic, sleep

import pytest
import yaml

from src.agent.skill_runner.catalog import preview
from src.agent.skill_runner.service import LocalSkillService
from src.engine.market.model_graph.config import config
from src.engine.market.model_graph.disclosures import control_claims, publication_date
from src.engine.market.model_graph.generation import GraphGeneration
from src.engine.market.model_graph.reference import listing_records
from src.engine.market.model_graph.service import GraphResearchService
from src.engine.market.model_graph.transport import text_only_process
from src.engine.market.model_graph.validation import connected_view, validate_graph
from tests.engine.test_model_relation_graph import original, request, start, wait


@pytest.fixture
def values():
    return yaml.safe_load(Path(__file__).with_name("model_graph_fixtures.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "case", ["success", "native_capability", "missing_initialization", "native_tool_call", "waiting"]
)
def test_actual_subprocess_protocol_and_cancellation(tmp_path, monkeypatch, case):
    from src.engine.market.model_graph import transport

    real = transport.subprocess.Popen
    owned = []

    def popen(*args, **kwargs):
        process = real(*args, **kwargs)
        owned.append(process)
        return process

    monkeypatch.setattr(transport.subprocess, "Popen", popen)
    began = monotonic()
    command = [
        sys.executable,
        str(Path(__file__).with_name("model_graph_cli_fixture.py")),
        str(Path(__file__).with_name("model_graph_fixtures.yaml")),
        case,
    ]

    def cancelled():
        return case == "waiting" and monotonic() - began > 1

    if case == "success":
        result = text_only_process(command, None, tmp_path, "", config()["limits"], cancelled, lambda event: None)
        assert result["result"] == '{"available":true}'
    else:
        with pytest.raises((ValueError, InterruptedError)):
            text_only_process(command, None, tmp_path, "", config()["limits"], cancelled, lambda event: None)
    assert monotonic() - began < 5
    assert owned and all(process.poll() is not None for process in owned)


def test_ordinary_model_json_uses_repair(tmp_path, monkeypatch):
    generation = GraphGeneration({"backend": "workbuddy"}, tmp_path, lambda: False)
    monkeypatch.setattr(generation, "_workbuddy", lambda prompt: {"text": "{available: true,}", "backend": "fixture"})
    assert generation.complete("Controlled parser fixture") == {"available": True}


def test_hidden_bridge_removes_disconnected_facts(values):
    graph = validate_graph(values, original(values), request(values))
    graph["nodes"].append({"id": "gamma", "name": "Gamma"})
    graph["edges"] = [{**graph["edges"][0], "source": "beta", "target": "gamma"}]
    assert connected_view(graph)["edges"] == []
    assert [node["id"] for node in connected_view(graph)["nodes"]] == [values["target"]]


def test_quote_span_selection_preserves_exact_original_and_rejects_fabrication(values):
    corpus = original(values)
    assert "".join(corpus.sources[0]["quote_spans"].values()) == values["text"]
    payload = copy.deepcopy(values)
    payload["edges"][0]["evidence"] = [{"source_id": "E1", "quote_id": "E1:1"}]
    graph = validate_graph(payload, corpus, request(values))
    assert graph["edges"][0]["evidence_items"][0]["quote"] == values["text"]
    payload["edges"][0]["evidence"][0]["quote_id"] = "E1:invented"
    with pytest.raises(ValueError, match="span"):
        validate_graph(payload, corpus, request(values))
    payload["edges"][0]["evidence"][0].update(quote_id="E1:1", quote="Altered original")
    with pytest.raises(ValueError, match="altered"):
        validate_graph(payload, corpus, request(values))


def test_research_visual_preserves_labels_and_does_not_invent_price_metrics(values):
    from src.frontend.service.model_relation_visuals import model_relation_figure

    graph = validate_graph(values, original(values), request(values))
    figure = model_relation_figure(graph, values["target"])
    lines = [trace for trace in figure.data if trace.mode == "lines"]
    assert lines[0].name == "Supplier to customer · Source-stated"
    localized = model_relation_figure(graph, values["target"], "zh")
    assert localized.data[0].name == "供货关系 · 原文支持"
    assert "权重" not in str(lines[0].hovertext)
    assert all("涨跌" not in (trace.hovertemplate or "") for trace in figure.data)
    assert any(annotation.showarrow for annotation in figure.layout.annotations)


def test_research_visual_spreads_branches_and_keeps_single_chains_layered(values, monkeypatch):
    from src.engine.market.model_graph.topology import branch_view
    from src.frontend.service.model_relation_visuals import model_relation_figure
    from tests.engine.test_model_relation_graph import run_layered_fixture

    workflow, status, _, _ = run_layered_fixture(values, monkeypatch, 3)
    assert status == "completed"
    graph = workflow.graph
    overview = model_relation_figure(graph, values["target"], "zh")
    assert overview.layout.xaxis.visible is False
    positions = {
        record[0]: (x, y)
        for trace in overview.data
        if trace.mode == "markers+text"
        for x, y, record in zip(trace.x, trace.y, trace.customdata, strict=True)
    }
    assert positions[values["target"]] == (0, 0)
    assert len(set(positions.values())) == len(graph["nodes"])
    assert any(y > 0 for _, y in positions.values()) and any(y < 0 for _, y in positions.values())
    chain = branch_view(graph, "event")
    figure = model_relation_figure(chain, values["target"], "zh")
    assert figure.layout.xaxis.visible is True
    assert all(y == 0 for trace in figure.data if trace.mode == "markers+text" for y in trace.y)


def test_historical_undated_source_is_candidate_and_bad_interval_fails(values):
    history = {**request(values), "as_of": (date.today() - timedelta(days=1)).isoformat()}
    graph = validate_graph(values, original(values), history)
    assert graph["edges"][0]["classification"] == "candidate"
    payload = copy.deepcopy(values)
    payload["edges"][0].update(valid_from="2025-02-01", valid_to="2025-01-01")
    with pytest.raises(ValueError, match="interval"):
        validate_graph(payload, original(values), request(values))


@pytest.mark.parametrize(
    "change",
    [
        {"backend": "api"},
        {"depth": 99},
        {"urls": ["file:///private"]},
        {"urls": ["https://example.com/?api_key=private"]},
        {"model_name": "--permission"},
    ],
)
def test_request_boundary(client, values, change):
    with pytest.raises(ValueError):
        GraphResearchService().normalize({"symbol": values["target"], "market": "CN", **change})


def test_graph_skill_preview_preserves_workbuddy_without_relaxing_other_families():
    result = preview(
        {
            "skill": "quant-stock-relations",
            "request": {"symbol": "600519", "market": "CN"},
            "provider": {"backend": "workbuddy", "model_name": "hy3"},
        }
    )
    assert result["family"] == "relation_graph" and result["provider"]["backend"] == "workbuddy"
    assert not result["model_called"]
    with pytest.raises(ValueError):
        preview(
            {"skill": "quant-stock-analysis", "request": {"symbol": "600519"}, "provider": {"backend": "workbuddy"}}
        )


def test_background_cancel_releases_slot_without_result(client, monkeypatch, values):
    from src.engine.market.model_graph import service as module

    entered = Event()

    class BlockingGeneration:
        def __init__(self, selection, directory, cancelled):
            self.cancelled, self.calls = cancelled, []

        def complete(self, prompt):
            entered.set()
            while not self.cancelled():
                sleep(0.02)
            raise InterruptedError("Controlled cancellation")

    service, first = start(client, monkeypatch, values)
    assert wait(service, first["run_id"])["status"] == "completed"
    monkeypatch.setattr(module, "GraphGeneration", BlockingGeneration)
    service = GraphResearchService()
    run = service.start({key: value for key, value in first["request"].items() if key != "company_name"})
    assert entered.wait(5)
    service.store.cancel(run["run_id"])
    assert wait(service, run["run_id"])["status"] == "cancelled"
    with pytest.raises(ValueError):
        service.result(run["run_id"])
    assert (str(service.store.root), run["run_id"]) not in module.ACTIVE


def test_unsafe_public_destinations_and_cross_origin_are_blocked(client):
    from src.core.network_policy import network_session

    with network_session(public_only=True) as session, pytest.raises(ValueError):
        session.get("http://127.0.0.1/", timeout=1)
    response = client.post("/api/v1/relations/research/runs", json={}, headers={"origin": "https://foreign.example"})
    assert response.status_code == 403


def test_unknown_id_cannot_escape_storage(client):
    with pytest.raises(ValueError):
        GraphResearchService().store.get("../private")


def test_registered_skill_executes_graph_workflow(client, monkeypatch, values):
    service, first = start(client, monkeypatch, values)
    assert wait(service, first["run_id"])["status"] == "completed"
    result = LocalSkillService().run(
        {
            "skill": "quant-stock-relations",
            "provider": {"backend": "qoder"},
            "request": {
                key: value for key, value in first["request"].items() if key not in {"company_name", "backend"}
            },
        }
    )
    assert result["status"] == "completed"
    assert result["result"]["graph"]["edges"]
    assert result["result"]["graph"]["skill"] == "quant-stock-relations"


def test_react_discovery_is_not_evidence_until_original_read(client, monkeypatch, values):
    from src.engine.market.model_graph import service as module
    from src.engine.market.model_graph.evidence import EvidenceCorpus
    from tests.engine.test_model_relation_graph import FixtureGeneration

    class PlanningGeneration(FixtureGeneration):
        def complete(self, prompt):
            if not self.calls:
                self.calls.append({"model": "explicit-planning-fixture"})
                return {"action": "read", "url": "https://example.org/original"}
            if len(self.calls) == 1:
                self.calls.append({"model": "explicit-planning-fixture"})
                return copy.deepcopy(values)
            return super().complete(prompt)

    def search(corpus, query):
        assert not corpus.sources
        corpus.candidates = [{"url": "https://example.org/original", "evidence": False}]
        return corpus.candidates

    monkeypatch.setattr(module, "GraphGeneration", PlanningGeneration)
    monkeypatch.setattr(EvidenceCorpus, "search", search)
    monkeypatch.setattr(EvidenceCorpus, "read", lambda corpus, url: corpus.add("Original", values["text"], url=url))
    service = GraphResearchService()
    run = service.start({"symbol": values["target"], "market": "CN", "depth": 1})
    assert wait(service, run["run_id"])["status"] == "completed"
    assert len(service.store.result(run["run_id"])["calls"]) == 3


def test_listing_dimensions_require_source_specific_relationships():
    selection = {"symbol": "600519", "company_name": "Alpha", "market": "CN", "as_of": "2026-10-31"}
    source_data = {
        "profile": ({"公司简介": "目前控股股东为示例集团。"}, "https://example.org/profile"),
        "capital": {
            "jjcg": [
                {"HOLDER_NAME": "示例ETF", "REPORT_DATE": "2026-09-30", "FUND_CODE": "510000"},
                {"HOLDER_NAME": "示例ETF联接", "REPORT_DATE": "2026-09-30", "FUND_CODE": "000000"},
                {"HOLDER_NAME": "未披露ETF", "REPORT_DATE": "2026-11-30", "FUND_CODE": "510001"},
            ]
        },
        "operations": {
            "zygcfx": [
                {"MAINOP_TYPE": "2", "REPORT_DATE": "2026-09-30", "ITEM_NAME": "公开产品", "MBI_RATIO": 0.5},
                {"MAINOP_TYPE": "3", "REPORT_DATE": "2026-09-30", "ITEM_NAME": "国内"},
            ]
        },
        "filings": [{"art_code": "AN20261031001", "title": "定期公告", "notice_date": "2026-10-31"}],
        "news": [{"title": "Another issuer", "url": "https://example.org/news", "published_at": "2026-10-30"}],
    }
    records = listing_records(selection, source_data)
    assert {row["edge"]["relation_type"] for row in records} == {
        "control",
        "fund_holding",
        "product",
        "operates_in",
        "issuer_filing",
    }
    holding = next(row for row in records if row["edge"]["relation_type"] == "fund_holding")
    assert holding["title"] == "示例ETF" and holding["report_period"] == "2026-09-30"
    assert holding["published_at"] is None


def test_issuer_notes_establish_named_direct_links_without_promoting_mentions():
    pages = [
        "样本乙方股份有限公司 2025 年度财务报表附注\n"
        "本公司母公司为样本甲投资有限公司。样本甲投资有限公司实际控制方为\n样本母集团股份有限公司。"
        "样本外集团股份有限公司实际控制方为无关股东股份有限公司。",
        "样本乙方股份有限公司 2025 年度财务报表附注\n"
        "本期取得股权后，本公司仍对样本丙科技有限公司实施控制。本公司与其他公司存在采购往来。",
    ]
    issuer, period, claims = control_claims(pages)
    assert issuer == "样本乙方股份有限公司" and period == "2025-12-31"
    assert [(item["source"], item["target"]) for item in claims] == [
        ("样本甲投资有限公司", issuer),
        ("样本母集团股份有限公司", "样本甲投资有限公司"),
        (issuer, "样本丙科技有限公司"),
    ]
    assert publication_date("https://static.cninfo.com.cn/finalpage/2026-04-24/1225000000.PDF") == "2026-04-24"
    assert publication_date("https://example.org/finalpage/2026-04-24/1225000000.PDF") is None
