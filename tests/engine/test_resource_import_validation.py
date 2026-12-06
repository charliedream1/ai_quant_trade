"""Lossless import, stale previews and atomic failure behavior."""

from io import BytesIO
from pathlib import Path

import openpyxl
import pytest
from playwright.sync_api import expect, sync_playwright

from src.engine.market.resource_pool import ResourcePoolService
from src.engine.market.resource_transfer import ResourceImportService
from src.frontend.service.resource_import_ui import ResourceImportUIMixin


def test_import_preserves_codes_and_preview_does_not_create_pool(client):
    service = ResourcePoolService()
    transfer = ResourceImportService(service.repo)
    content = b"symbol,weight\n000001,0\n000002,1\n"
    report = transfer.preview(None, "codes.csv", content)
    assert report["valid"]
    assert [row["symbol"] for row in report["rows"]] == ["000001", "000002"]
    assert not service.list_pools()
    result = transfer.commit(None, "codes.csv", content, preview_hash=report["preview_hash"])
    rows = {row["symbol"]: row for row in service.list_items(result["pool_id"])}
    assert rows["000001"]["weight"] == 0


@pytest.mark.parametrize("weight", ["garbage", "NaN", "Infinity", "-0.5"])
def test_bad_weights_block_whole_batch(client, weight):
    service = ResourcePoolService()
    transfer = ResourceImportService(service.repo)
    content = f"symbol,weight\n600519,1\n000001,{weight}\n".encode()
    report = transfer.preview(None, "bad.csv", content)
    assert report["errors"][0]["row"] == 3
    with pytest.raises(ValueError, match="校验未通过"):
        transfer.commit(None, "bad.csv", content)
    assert not service.list_pools()


def test_stale_preview_and_duplicate_records_are_rejected(client):
    service = ResourcePoolService()
    pool = service.create_pool("stable")
    transfer = ResourceImportService(service.repo)
    content = b"symbol\n600519\n"
    report = transfer.preview(pool["id"], "pool.csv", content)
    service.repo.update("resource_pools", pool["id"], {"description": "changed"})
    with pytest.raises(ValueError, match="重新校验"):
        transfer.commit(pool["id"], "pool.csv", content, preview_hash=report["preview_hash"])
    assert not service.list_items(pool["id"])
    assert not transfer.preview(pool["id"], "dup.csv", b"symbol\n600519\n600519\n")["valid"]


def test_transaction_rolls_back_mid_batch_failure(client, monkeypatch):
    service = ResourcePoolService()
    transfer = ResourceImportService(service.repo)
    original = transfer._write

    def fail_second(pool_id, row):
        if row["symbol"] == "000001":
            raise RuntimeError("injected storage failure")
        original(pool_id, row)

    monkeypatch.setattr(transfer, "_write", fail_second)
    with pytest.raises(RuntimeError, match="storage failure"):
        transfer.commit(None, "pool.csv", b"symbol\n600519\n000001\n")
    assert not service.list_pools()
    assert service.repo.db.scalar("SELECT COUNT(*) FROM resource_pool_items") == 0


def test_excel_formulas_and_unknown_headers_are_rejected(client):
    transfer = ResourceImportService(ResourcePoolService().repo)
    with pytest.raises(ValueError, match="缺少证券代码"):
        transfer.preview(None, "wrong.csv", b"whatever\n600519\n")
    # Test input is intentionally generated in memory; the shipped template is authored separately.
    workbook = openpyxl.Workbook()
    workbook.active.append(["symbol", "weight"])
    workbook.active.append(["000001", "=1+1"])
    stream = BytesIO()
    workbook.save(stream)
    with pytest.raises(ValueError, match="不允许公式"):
        transfer.preview(None, "formula.xlsx", stream.getvalue())


def test_import_panel_retains_file_parse_reason_and_clears_preview(client, tmp_path):
    path = tmp_path / "missing-symbol.csv"
    path.write_text("name\nExample\n", encoding="utf-8")
    status, rows, errors, download, state = ResourceImportUIMixin().resource_import_preview(None, path, "merge")
    assert status == "文件校验未通过" and rows.empty and download is None and state == {}
    assert "缺少证券代码" in errors.iloc[0]["message"]
    assert not ResourcePoolService().list_pools()


def test_browser_downloads_excel_template_and_explains_invalid_upload(cli_command):
    with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
        page = browser.new_page()
        page.add_init_script("localStorage.setItem('all-in-one-ui-lang','zh')")
        page.goto(
            cli_command.base_url + "/app/?module=market&view=watchlist&tab=pool-transfer",
            wait_until="domcontentloaded",
        )
        frame = page.frame_locator("iframe.workspace-frame.active")
        template = frame.locator("#resource-excel-template")
        expect(template).to_be_visible(timeout=90000)
        with page.expect_download() as download:
            template.click()
        assert download.value.suggested_filename.endswith(".xlsx")
        upload = frame.locator("#resource-pool-upload input[type=file]")
        upload.set_input_files({"name": "wrong-header.csv", "mimeType": "text/csv", "buffer": b"name\nExample\n"})
        expect(frame.locator("#resource-pool-upload")).to_contain_text("wrong-header")
        frame.locator("#resource-import-validate").click()
        expect(frame.locator("#resource-import-status")).to_contain_text("文件校验未通过")
        expect(frame.locator("#resource-import-errors")).to_contain_text("缺少证券代码")
        confirm = frame.get_by_role("button", name="确认导入", exact=True)
        expect(confirm).to_be_disabled()
        source = Path(__file__).resolve().parents[2] / "egs/examples/resource_pool_templates/universe.xlsx"
        frame.locator("#resource-pool-upload").get_by_role("button", name="清除", exact=True).click()
        expect(frame.locator("#resource-import-errors")).not_to_contain_text("缺少证券代码")
        upload.set_input_files(source)
        expect(frame.locator("#resource-pool-upload")).to_contain_text("universe")
        expect(confirm).to_be_disabled()
        frame.locator("#resource-import-validate").click()
        expect(confirm).to_be_enabled(timeout=30000)
        confirm.click()
        expect(frame.locator("#resource-import-status")).to_contain_text("导入完成")
        rows = ResourcePoolService().list_items()
        assert any(row["symbol"] == "000001" for row in rows)


def test_shipped_excel_template_without_declared_dimensions_imports(client):
    path = Path(__file__).resolve().parents[2] / "egs/examples/resource_pool_templates/universe.xlsx"
    service = ResourcePoolService()
    transfer = ResourceImportService(service.repo)
    report = transfer.preview(None, path.name, path.read_bytes())
    assert report["valid"]
    assert report["rows"][0]["symbol"] == "000001"
    result = transfer.commit(None, path.name, path.read_bytes(), preview_hash=report["preview_hash"])
    assert result["added"] == 2
