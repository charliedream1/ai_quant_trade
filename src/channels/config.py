"""Portable channel policy; credentials are resolved only from local environment files."""

from copy import deepcopy
from functools import lru_cache

import yaml

from src.core.config import PROJECT_ROOT
from src.core.env_file import resolve_env_value


@lru_cache(maxsize=8)
def _defaults(stamp: int) -> dict:
    return yaml.safe_load((PROJECT_ROOT / "egs/config/operations/channels.yaml").read_text(encoding="utf-8"))


def channel_config() -> dict:
    cfg = deepcopy(_defaults((PROJECT_ROOT / "egs/config/operations/channels.yaml").stat().st_mtime_ns))
    cfg["enabled"] = str(resolve_env_value(cfg["enabled_env"]) or cfg["enabled"]).lower() in {"true", "1", "yes"}
    return cfg


def credentials(name: str, cfg: dict | None = None) -> dict[str, str]:
    policy = (cfg or channel_config())["channels"][name]
    return {key.removesuffix("_env"): resolve_env_value(value) for key, value in policy.items() if key.endswith("_env")}
