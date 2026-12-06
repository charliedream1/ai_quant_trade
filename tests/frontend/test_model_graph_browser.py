"""The model mode preserves rule querying and reopens the same saved evidence graph."""

import json
import os
import re
import sys
from pathlib import Path
from threading import Event
from time import sleep

import yaml
from playwright.sync_api import expect, sync_playwright

from src.engine.market import rule_graph_jobs
from src.engine.market.model_graph.service import GraphResearchService
from tests.engine.test_model_relation_graph import start, wait
from tests.engine.test_rule_graph_jobs import finished


def test_browser_rule_graph_progress_releases_worker_on_navigation(cli_command, monkeypatch):
    real = rule_graph_jobs.subprocess.Popen
    workers = []

    def spawn(command, **kwargs):
        if command[1:3] != ["-m", "src.engine.market.rule_graph_worker"]:
            return real(command, **kwargs)
        script = Path(__file__).parents[1] / "engine/rule_graph_worker_fixture.py"
        worker = real([sys.executable, str(script), command[-1]], **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(rule_graph_jobs.subprocess, "Popen", spawn)
    with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
        page = browser.new_page(viewport={"width": 1500, "height": 1000})
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
        page.goto(cli_command.base_url + "/app/?module=market&view=relations", wait_until="domcontentloaded")
        frame = page.frame_locator("iframe.workspace-frame.active")
        button = frame.locator("#rule-graph-start")
        expect(button).to_be_visible(timeout=90000)
        frame.locator("#fundamentals-symbol textarea").fill("600519")
        button.click()
        progress = frame.locator("#rule-graph-status progress")
        expect(progress).to_be_visible(timeout=10000)
        assert 0 < int(progress.get_attribute("value")) < 100
        key = frame.locator("#rule-graph-run-id").locator("textarea,input").first.input_value()
        button.dispatch_event("click")
        frame.locator("#stock-research-tabs").get_by_role("tab", name="基本面", exact=True).click()
        expect(frame.locator("#stock-profile-load")).to_be_visible(timeout=5000)
        assert finished(rule_graph_jobs.RuleGraphJobs(), key, 10)["status"] == "cancelled"
        assert len(workers) == 1 and workers[0].poll() is not None


def test_model_graph_switch_history_preview_and_export(client, cli_command, monkeypatch, tmp_path):
    values = yaml.safe_load(Path("tests/engine/model_graph_fixtures.yaml").read_text(encoding="utf-8"))
    actual = os.environ.get("MODEL_GRAPH_BROWSER_RESULTS")
    if actual:
        service = GraphResearchService()
        records = json.loads(Path(actual).read_text(encoding="utf-8"))
        for record in records:
            assert record["run"]["status"] == "completed"
            service.store.save(record["run"])
            (service.store.directory(record["run"]["run_id"]) / "graph.json").write_text(
                json.dumps(record["graph"], ensure_ascii=False), encoding="utf-8"
            )
    else:
        service, run = start(client, monkeypatch, values)
        assert wait(service, run["run_id"])["status"] == "completed"
        records = [{"run": service.detail(run["run_id"]), "graph": service.store.result(run["run_id"])}]
    output = Path(os.environ.get("MODEL_GRAPH_BROWSER_OUTPUT", str(tmp_path)))
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
            page.goto(cli_command.base_url + "/app/?module=market&view=relations", wait_until="domcontentloaded")
            frame = page.frame_locator("iframe.workspace-frame.active")
            mode = frame.locator("#relation-graph-mode")
            expect(mode).to_be_visible(timeout=90000)
            mode.locator('label:has(input[value="model"])').click()
            expect(frame.locator("#model-graph-generate")).to_be_visible()
            for record in records:
                run = record["run"]
                service.store.event(run["run_id"], "cli", {"phase": "started", "backend": "qoder", "call": 1})
                service.store.event(run["run_id"], "cli", {"phase": "finished", "backend": "qoder", "call": 1})
                original = (service.store.directory(run["run_id"]) / "graph.json").read_bytes()
                frame.locator("#model-graph-run-id").locator("input,textarea").first.fill(run["run_id"])
                frame.locator("#model-graph-open").click()
                expect(frame.locator("#model-graph-cli-log")).to_contain_text("已返回结果")
                expected = record["graph"]["edges"][0]["description"]
                evidence = frame.locator("#model-graph-evidence")
                expect(evidence).to_contain_text(expected, timeout=30000)
                evidence.locator("summary").first.click()
                evidence.get_by_text("Frozen original context", exact=True).first.click()
                expect(evidence.locator("pre").first).to_be_visible()
                expect(frame.locator("#model-graph-plot .js-plotly-plot")).to_be_visible(timeout=30000)
                frame.locator("#model-graph-plot").scroll_into_view_if_needed()
                page.screenshot(path=str(output / (run["request"]["market"] + "-model-graph.png")))
                frame.locator("#model-graph-export").click()
                link = frame.locator("a[href*='graph.json']").first
                expect(link).to_be_visible(timeout=30000)
                with page.expect_download() as pending:
                    link.click()
                saved = output / (run["run_id"] + "-download.json")
                pending.value.save_as(str(saved))
                assert saved.read_bytes() == original
                assert (service.store.directory(run["run_id"]) / "graph.json").read_bytes() == original
                frame.locator("#model-graph-html-export").click()
                report = frame.frame_locator("#model-graph-html-preview iframe")
                expect(report.get_by_role("heading", name=re.compile("Relationship report"))).to_be_visible()
                html_path = service.store.directory(run["run_id"]) / "report.html"
                assert expected in html_path.read_text(encoding="utf-8")
            page.locator("#app-language-toggle").click()
            expect(frame.locator("#model-graph-generate")).to_have_text("Generate Skill graph")
            log = frame.locator("#model-graph-cli-log .graph-cli-log")
            expect(log.locator("[lang=en]").last).to_be_visible()
            expect(evidence).to_contain_text(expected)
            page.locator("#app-language-toggle").click()
            expect(frame.locator("#model-graph-generate")).to_have_text("用 Skill 生成图谱")
            expect(log.locator("[lang=zh]").last).to_be_visible()
            expect(evidence).to_contain_text(expected)
            page.set_viewport_size({"width": 420, "height": 900})
            frame.locator("#model-graph-plot").scroll_into_view_if_needed()
            expect(frame.locator("#model-graph-plot .js-plotly-plot")).to_be_visible()
            page.screenshot(path=str(output / "model-graph-mobile.png"))
            id_input = frame.locator("#model-graph-run-id").locator("input,textarea").first
            id_input.press("ControlOrMeta+A")
            id_input.press("Backspace")
            expect(id_input).to_have_value("")
            expect(frame.locator("#model-graph-cli-log .graph-cli-log")).to_have_count(0)
            expect(frame.locator("#model-graph-html-preview iframe")).to_have_count(0)
            mode.locator('label:has(input[value="rules"])').click()
            expect(frame.get_by_role("button", name="查询关系", exact=True)).to_be_visible()
        except Exception:
            page.screenshot(path=str(output / "failure.png"))
            (output / "failure-frame.txt").write_text(frame.locator("body").inner_text(), encoding="utf-8")
            raise
        finally:
            browser.close()


def test_browser_starts_and_cancels_research(client, cli_command, monkeypatch, tmp_path):
    from tests.engine.test_model_relation_graph import FixtureGeneration

    values = yaml.safe_load(Path("tests/engine/model_graph_fixtures.yaml").read_text(encoding="utf-8"))
    service, first = start(client, monkeypatch, values)
    assert wait(service, first["run_id"])["status"] == "completed"
    entered = Event()

    def blocking_complete(self, prompt):
        entered.set()
        while not self.cancelled():
            sleep(0.02)
        raise InterruptedError("Explicit browser cancellation fixture")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
            page.goto(cli_command.base_url + "/app/?module=market&view=relations", wait_until="domcontentloaded")
            frame = page.frame_locator("iframe.workspace-frame.active")
            mode = frame.locator("#relation-graph-mode")
            expect(mode).to_be_visible(timeout=90000)
            mode.locator('label:has(input[value="model"])').click()
            frame.locator("#fundamentals-symbol textarea").fill(values["target"])
            expect(frame.locator("#model-graph-generate")).to_have_text("用 Skill 生成图谱")
            frame.get_by_text("授权知识库证据", exact=True).click()
            frame.get_by_label("知识库（可选）", exact=True).fill(values["library"])
            frame.get_by_label("文档 ID（逗号分隔，可选）", exact=True).fill(str(first["request"]["document_ids"][0]))
            frame.locator("#model-graph-generate").click()
            key = frame.locator("#model-graph-run-id").locator("textarea,input").first
            expect(key).not_to_have_value("", timeout=30000)
            completed = key.input_value()
            assert wait(service, completed)["status"] == "completed"
            assert len(service.store.result(completed)["calls"]) == 2
            expect(frame.locator("#model-graph-plot .js-plotly-plot")).to_be_visible(timeout=10000)
            monkeypatch.setattr(FixtureGeneration, "complete", blocking_complete)
            frame.locator("#model-graph-generate").click()
            expect(key).not_to_have_value(completed, timeout=30000)
            pending = key.input_value()
            assert entered.wait(5)
            model_status = frame.locator("#model-graph-status")
            expect(model_status).to_contain_text("Extracting relationships", timeout=10000)
            expect(model_status.locator("progress")).to_have_attribute("value", "60", timeout=5000)
            expect(model_status.locator("progress")).to_be_visible()
            model_status.scroll_into_view_if_needed()
            page.screenshot(path=str(tmp_path / "stalled-model-graph.png"))
            model_status.locator("[data-graph-cancel]").click()
            assert wait(service, pending)["status"] == "cancelled"
            expect(frame.locator("#model-graph-status")).to_contain_text("cancelled", timeout=10000)

            entered.clear()
            frame.locator("#model-graph-generate").click()
            expect(key).not_to_have_value(pending, timeout=30000)
            leaving = key.input_value()
            assert entered.wait(5)
            frame.locator("#stock-research-tabs").get_by_role("tab", name="基本面", exact=True).click()
            expect(frame.locator("#stock-profile-load")).to_be_visible(timeout=5000)
            assert wait(service, leaving)["status"] == "cancelled"
        finally:
            browser.close()
