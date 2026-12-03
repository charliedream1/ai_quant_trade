from datetime import timedelta
from types import SimpleNamespace

import pytest
from requests.exceptions import ReadTimeout

from src.core.repository import Repository
from src.core.timeutil import utc_now, utc_now_iso
from src.data import eastmoney
from src.scheduler import executor
from src.scheduler.jobs import execute_scheduled_job


@pytest.mark.parametrize("backup_recovers", [True, False])
def test_scheduled_news_retries_both_feeds_without_counting_stale_news_as_fetched(client, monkeypatch, backup_recovers):
    monkeypatch.setenv("ALL_IN_ONE_DATA_MODE", "real")
    repo = Repository()
    stamp = utc_now_iso()
    repo.db.execute(
        "INSERT INTO news_items (source, category, title, summary, url, published_at, fetched_at, keywords, dedup_hash)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("old feed", "finance", "市场存量新闻", "", "https://example.org/old", stamp, stamp, "[]", "old-news"),
    )
    calls = []

    def primary(_provider):
        calls.append("primary")
        raise ReadTimeout()

    def backup(_provider):
        calls.append("backup")
        if not backup_recovers or calls.count("backup") == 1:
            raise ReadTimeout()
        return [
            {
                "source": "新浪7x24",
                "category": "finance",
                "title": "股市新新闻",
                "summary": "",
                "url": "https://example.org/new",
                "published_at": stamp,
                "fetched_at": stamp,
                "keywords": [],
                "sentiment": "neutral",
            }
        ]

    delays = []

    def advance_cooldown(seconds):
        delays.append(seconds)
        expiry, reason = eastmoney._RETRY_AFTER["global-news"]
        eastmoney._RETRY_AFTER["global-news"] = expiry - seconds, reason

    monkeypatch.setattr(eastmoney, "_CACHE", {"global-news": (eastmoney.time.monotonic(), [])})
    monkeypatch.setattr(eastmoney, "_RETRY_AFTER", {})
    monkeypatch.setattr(eastmoney.EastmoneyDataSource, "_load_global_news", primary)
    monkeypatch.setattr(eastmoney.EastmoneyDataSource, "_load_global_news_sina", backup)
    monkeypatch.setattr(
        executor, "time", SimpleNamespace(sleep=advance_cooldown, perf_counter=executor.time.perf_counter)
    )
    service = executor.SchedulerService(repo)
    job = service.create({"name": "Scheduled news", "job_type": "news_fetch", "enabled": False})
    run = service.trigger(job["job_id"])

    assert calls == ["primary", "backup", "primary", "backup"]
    assert delays == [65]
    assert "已重试 1 次" in run["result_summary"]
    assert repo.db.scalar("SELECT COUNT(*) FROM news_items WHERE dedup_hash='old-news'") == 1
    if backup_recovers:
        assert run["status"] == "成功"
        assert "新浪7x24" in run["result_summary"]
        assert "新入库 1 条" in run["result_summary"]
        assert repo.db.scalar("SELECT COUNT(*) FROM news_items") == 2
    else:
        assert run["status"] == "失败"
        assert "东方财富" in run["error_msg"]
        assert "新浪" in run["error_msg"]
        assert repo.db.scalar("SELECT COUNT(*) FROM news_items") == 1


def test_data_maintain_prunes_cache_and_repairs_fts(client):
    repo = Repository()
    old_time = _days_ago(45)
    fresh_time = utc_now_iso()
    source = repo.insert(
        "remote_sources",
        {
            "source_type": "feishu",
            "name": "maintain-source",
            "conn_config": "{}",
            "enabled": 1,
            "status": "connected",
            "created_at": fresh_time,
            "updated_at": fresh_time,
        },
    )
    repo.insert(
        "remote_docs_cache",
        {
            "source_id": source["id"],
            "remote_id": "old-doc",
            "title": "旧缓存",
            "summary": "",
            "content": "",
            "local_path": "",
            "fetched_at": old_time,
            "created_at": old_time,
            "updated_at": old_time,
        },
    )
    repo.insert(
        "remote_docs_cache",
        {
            "source_id": source["id"],
            "remote_id": "fresh-doc",
            "title": "新缓存",
            "summary": "",
            "content": "",
            "local_path": "",
            "fetched_at": fresh_time,
            "created_at": fresh_time,
            "updated_at": fresh_time,
        },
    )
    repo.insert(
        "kb_qa_history",
        {
            "question": "旧问答",
            "answer": "旧答案",
            "cited_docs": "",
            "model_name": "",
            "created_at": old_time,
        },
    )
    repo.insert(
        "kb_documents",
        {
            "title": "索引修复样例",
            "doc_type": "note",
            "category_id": 0,
            "summary": "FTS should be repaired",
            "content": "动量因子观察",
            "file_path": "",
            "source": "",
            "tags": "",
            "status": "ready",
            "imported_at": fresh_time,
            "updated_at": fresh_time,
        },
    )
    repo.db.execute("DELETE FROM kb_documents_fts")

    result = execute_scheduled_job(
        {
            "job_type": "data_maintain",
            "target": {
                "news_retain_days": 0,
                "remote_cache_retain_days": 30,
                "qa_history_retain_days": 30,
                "execution_keep_per_job": 0,
                "rebuild_fts_on_mismatch": True,
                "optimize_fts": True,
                "wal_checkpoint": False,
                "database_optimize": False,
            },
        }
    )

    assert result["status"] == "成功"
    assert result["details"]["deleted_remote_cache"] == 1
    assert result["details"]["deleted_qa_history"] == 1
    assert result["details"]["fts"]["kb_documents_fts"]["rebuilt"] is True
    assert repo.db.scalar("SELECT COUNT(*) FROM remote_docs_cache") == 1
    assert repo.db.scalar("SELECT COUNT(*) FROM kb_qa_history") == 0
    assert repo.db.scalar("SELECT COUNT(*) FROM kb_documents_fts") == 1


def _days_ago(days: int) -> str:
    return (utc_now() - timedelta(days=days)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
