"""Local SAG2 readiness and scoped index preparation without network calls."""

import sqlite3
from contextlib import closing

from src.core.env_file import resolve_env_value

from .config import knowledge_config
from .files import KnowledgeFiles
from .sag2_index import SAG2Index
from .sag2_source.native_rank import select_native
from .semantic_ranking import SemanticRanking


def readiness():
    cfg = knowledge_config()["sag2"]["jev"]
    with closing(sqlite3.connect(":memory:")) as connection:
        try:
            connection.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
            fts = True
        except sqlite3.OperationalError:
            fts = False
        rank_fallback = select_native(connection) if fts else "fts5_unavailable"
    return {
        "backend": "sag2",
        "fts5_available": fts,
        "rank_backend": "python" if rank_fallback else "c",
        "rank_fallback_reason": rank_fallback,
        "network_checked": False,
        "jev_configured": all(resolve_env_value(cfg[key]) for key in ("base_url_env", "model_env")),
        "embedding_configured": SemanticRanking("embedding").configured(),
        "rerank_configured": SemanticRanking("rerank").configured(),
        "strategies": ["auto", "jev", "embedding", "rerank", "bm25"],
    }


def prepare_index(payload, repo=None):
    files = KnowledgeFiles(repo)
    identifier = payload.get("document_id")
    if identifier is not None and (type(identifier) is not int or identifier <= 0):
        raise ValueError("Document ID must be a positive integer")
    rows = files.documents(
        payload.get("library_name"),
        session_id=str(payload.get("session_id") or ""),
        document_id=identifier,
        category_id=payload.get("category_id"),
    )
    if identifier is not None and not rows:
        raise ValueError("Document is outside the selected library/session")
    index = SAG2Index(files.repo, rows)
    try:
        return {
            "backend": "sag2",
            "documents": len(rows),
            "chunks": len(index.rows),
            "index_reused": index.reused,
            "rank_backend": index.rank_backend,
            "rank_fallback_reason": index.rank_fallback_reason,
            "status": "ready",
        }
    finally:
        index.close()
