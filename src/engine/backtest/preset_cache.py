"""Persist pool manifests and immutable daily observations on first use."""

import hashlib
import io
import json
from pathlib import Path
from uuid import uuid4

import pandas as pd
import requests
from filelock import FileLock, Timeout

from src.core.config import get_settings
from src.core.page_work import check

from .preset_catalog import preset_config


def cache_root() -> Path:
    root = get_settings().data_dir.resolve()
    directory = (root / preset_config()["directory"]).resolve()
    if not directory.is_relative_to(root):
        raise ValueError("研究预设缓存目录超出数据目录")
    return directory


def digest(value) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def locked(path: Path):
    cfg = preset_config()["download"]
    path.parent.mkdir(parents=True, exist_ok=True)
    return FileLock(str(path.with_suffix(path.suffix + ".lock")), timeout=cfg["lock_seconds"])


def atomic_bytes(path: Path, content: bytes):
    staging = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    staging.write_bytes(content)
    staging.replace(path)


def read_manifest(path: Path, factory):
    try:
        with locked(path):
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("sha256") != digest(data.get("payload")):
                    raise ValueError("股票池清单校验失败")
                return data
            result = factory()
            data = {"payload": result, "sha256": digest(result)}
            atomic_bytes(path, json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"))
            return data
    except Timeout as exc:
        raise ValueError("股票池正在由其他任务准备，请稍后加载") from exc


def _download(name: str) -> bytes:
    cfg = preset_config()
    archive = cfg["reference_archive"]
    options = cfg["download"]
    roots = [archive["root"], *archive.get("mirrors", [])]
    urls = [f"{root}/{name}" for root in roots] * (options["retries"] + 1)
    if api := archive.get("contents_api"):
        urls.append(api.format(path=name))
    for url in urls:
        check()
        try:
            with requests.get(
                url,
                headers={"Accept": "application/vnd.github.raw+json"},
                timeout=options["timeout_seconds"],
                stream=True,
            ) as response:
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_content(chunk_size=65536):
                    check()
                    content.extend(chunk)
                    if len(content) > options["max_bytes"]:
                        raise ValueError("历史归档单文件超出配置上限")
                if not content.startswith(b"PAR1") or not content.endswith(b"PAR1"):
                    raise ValueError("历史数据源未返回 Parquet 数据")
                return bytes(content)
        except (requests.RequestException, ValueError):
            continue
    raise ValueError("下载历史归档失败，请检查网络后重试")


def source_table(name: str, required: set[str]) -> pd.DataFrame:
    cfg = preset_config()["reference_archive"]
    revision = hashlib.sha256(cfg["root"].encode()).hexdigest()[:16]
    root = (cache_root() / "sources" / revision).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("历史归档文件名不合法")
    with locked(path):
        downloaded = not path.is_file()
        raw = _download(name) if downloaded else path.read_bytes()
        try:
            table = pd.read_parquet(io.BytesIO(raw))
        except (ValueError, OSError) as exc:
            raise ValueError("无法解析历史行情 Parquet") from exc
        if required - set(table.columns) or table.empty:
            raise ValueError("历史归档缺少必需字段")
        if downloaded:
            atomic_bytes(path, raw)
        return table
