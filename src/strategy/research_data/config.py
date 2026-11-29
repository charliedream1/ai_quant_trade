"""Research data and strategy definitions remain separate from source code."""

import hashlib
import json
from functools import lru_cache

import yaml

from src.core.config import PROJECT_ROOT


@lru_cache(maxsize=1)
def research_config() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "egs/config/strategies/strategy_research.yaml").read_text(encoding="utf-8"))


def policy_digest() -> str:
    cfg = research_config()
    return hashlib.sha256(
        json.dumps(
            {key: cfg[key] for key in ("version", "defaults")}, sort_keys=True, ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    ).hexdigest()
