"""Cache real market responses and original filings for opt-in acceptance."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from loguru import logger
from pypdf import PdfReader

from src.core.network_policy import network_session
from src.data.eastmoney import EastmoneyDataSource


def download(url: str, target: Path, timeout: float) -> bytes:
    if not target.is_file():
        with network_session(public_only=True) as session:
            response = session.get(url, timeout=(4, timeout), allow_redirects=False)
            response.raise_for_status()
            if response.status_code >= 300:
                raise ValueError("Acceptance sources cannot silently redirect")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.content)
    return target.read_bytes()


def filings(cfg: dict, cache: Path) -> dict:
    result = {}
    for symbol, definition in cfg["filings"].items():
        target = cache / (symbol + "-annual-2023-cninfo.pdf")
        raw = download(definition["url"], target, cfg["timeout_seconds"])
        pages = [page.extract_text() or "" for page in PdfReader(target).pages]
        text = "\n".join(f"--- page {index + 1} ---\n{page}" for index, page in enumerate(pages))
        (cache / (symbol + "-annual-2023.txt")).write_text(text, encoding="utf-8")
        result[symbol] = {
            **definition,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "pages": len(pages),
            "file": target.name,
        }
        logger.info("Original filing archived | symbol={} pages={}", symbol, len(pages))
    return result


def verify_financial_sources(cfg: dict, cache: Path) -> dict:
    manifest = cache / "filings-manifest.json"
    if not manifest.is_file():
        manifest.write_text(json.dumps(filings(cfg, cache), indent=2), encoding="utf-8")
    records = json.loads(manifest.read_text(encoding="utf-8"))
    for symbol, values in cfg["financial_values"].items():
        record = records[symbol]
        raw = (cache / record["file"]).read_bytes()
        if not raw.startswith(b"%PDF") or hashlib.sha256(raw).hexdigest() != record["sha256"]:
            raise ValueError("Original financial source integrity failed")
        text = (cache / (symbol + "-annual-2023.txt")).read_text(encoding="utf-8").replace(",", "")
        for key in ("assets", "liabilities", "parent_equity", "parent_profit", "operating_cash"):
            if f"{values[key] / values['reported_scale']:.2f}" not in text:
                raise ValueError("Financial acceptance input does not match the original reported unit")
    return records


def market(cfg: dict, cache: Path) -> dict:
    provider = EastmoneyDataSource(timeout_seconds=cfg["timeout_seconds"])
    symbols = sorted(set(cfg["etf_symbols"] + cfg["sector_etfs"] + cfg["stock_symbols"] + [cfg["calendar_symbol"]]))

    def one(symbol):
        path = cache / (symbol + "-raw-history.json")
        if path.is_file():
            return symbol, json.loads(path.read_text(encoding="utf-8"))
        errors = []
        for source in ["tencent", "eastmoney"]:
            try:
                rows = getattr(provider, "_load_kline_" + source)(
                    symbol,
                    "daily",
                    cfg["history_count"],
                    "none",
                    start_date=cfg["history_start"],
                    end_date=cfg["end_date"],
                )
                rows = [row for row in rows if cfg["history_start"] <= row["date"] <= cfg["end_date"]]
                if len(rows) < 200:
                    raise ValueError("Insufficient actual history")
                provider._validate_kline(rows, "acceptance " + source)
                if source == "eastmoney":
                    rows = [{**row, "volume": float(row["volume"]) * 100} for row in rows]
                path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
                logger.info("Actual history cached | symbol={} source={} bars={}", symbol, source, len(rows))
                return symbol, rows
            except Exception as exc:
                errors.append(type(exc).__name__)
        raise RuntimeError(f"Actual history unavailable: {symbol}, {errors}")

    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=cfg["workers"]) as executor:
        return dict(executor.map(one, symbols))
