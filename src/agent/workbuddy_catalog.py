"""Resolve WorkBuddy's configured or rotated local product catalogue."""

from pathlib import Path

from json_repair import loads

from src.core.env_file import resolve_env_value
from src.engine.market.model_graph.config import config


def product_catalog_path() -> Path | None:
    cfg = config()["workbuddy"]
    value = resolve_env_value(cfg["product_env"])
    if not value:
        return None
    configured = Path(value)
    if configured.is_absolute() and configured.is_file():
        return configured
    if not configured.is_absolute() or not configured.name.startswith(cfg["cache_prefix"]):
        return None
    directory = configured.parent.resolve()
    try:
        candidates = sorted(
            (
                path
                for path in directory.glob(cfg["cache_prefix"] + "*.json")
                if path.is_file()
                and path.resolve().parent == directory
                and path.stat().st_size <= cfg["catalog_max_bytes"]
            ),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
        for path in candidates:
            metadata = loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(metadata, dict) and metadata.get("models") and isinstance(metadata["models"], list):
                return path
    except OSError:
        return None
    return None
