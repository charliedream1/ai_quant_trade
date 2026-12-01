"""Adapted from Zleap Team's MIT-licensed SAG2 reference retrieval."""

import sqlite3


def quote_term(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def rank_rows(connection: sqlite3.Connection, expression: str, limit: int, native: bool) -> list[tuple[int, float]]:
    # Both scorers use the original index's equal weights for title, heading and body.
    if native:
        stats = connection.execute(
            "SELECT sag_stats(passages) FROM passages WHERE passages MATCH ? LIMIT 1", (expression,)
        ).fetchone()
        if stats is None:
            return []
        return connection.execute(
            "SELECT rowid,sag_bm25(passages,?) AS score FROM passages WHERE passages MATCH ? "
            "ORDER BY score,rowid LIMIT ?",
            (stats[0], expression, limit),
        ).fetchall()
    return connection.execute(
        "SELECT rowid,bm25(passages) AS score FROM passages WHERE passages MATCH ? ORDER BY score,rowid LIMIT ?",
        (expression, limit),
    ).fetchall()


def interleave(lists: list[list[dict]], limit: int) -> list[dict]:
    """Use the reference expansion order and deduplicate scoped chunk IDs."""
    if limit <= 0:
        return []
    hits: list[dict] = []
    seen: set[int] = set()
    for rank in range(max(map(len, lists), default=0)):
        for rows in lists:
            if rank >= len(rows):
                continue
            row = rows[rank]
            identifier = row["chunk_id"]
            if identifier in seen:
                continue
            seen.add(identifier)
            hits.append(row)
            if len(hits) == limit:
                return hits
    return hits
