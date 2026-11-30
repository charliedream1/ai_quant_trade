"""Public index history and company disclosure fields."""

from datetime import date
from math import isfinite

from src.core.page_work import check
from src.engine.economics.config import economics_config

from .eastmoney import _http_get
from .symbols import parse_symbol


def index_history(market: str, index: str, sessions: int):
    config = economics_config()
    policy = config["market_history"]
    if index not in policy.get(market.lower(), {}) or sessions not in dict(policy["windows"]).values():
        raise ValueError("请选择当前市场的有效指数和区间")
    return _index_rows(market, index, sessions)


def dated_index_history(market: str, index: str, first: str, last: str, limit: int):
    return _index_rows(market, index, limit, first, last)


def _index_rows(market: str, index: str, sessions: int, first: str = "", last: str = ""):
    config = economics_config()
    policy = config["market_history"]
    symbol = "hk" + index if market == "HK" else index
    response = _http_get(
        policy["endpoint"],
        params={"param": f"{symbol},day,{first},{last},{sessions},"},
        headers={"Referer": "https://gu.qq.com/"},
        timeout=config["defaults"]["read_seconds"],
    )
    response.raise_for_status()
    check()
    values = ((response.json().get("data") or {}).get(symbol) or {}).get("day") or []
    rows = {}
    for row in values[-sessions:]:
        try:
            stamp, close = date.fromisoformat(row[0]).isoformat(), float(row[2])
        except (IndexError, TypeError, ValueError):
            continue
        if isfinite(close) and close > 0 and (not first or first <= stamp <= last):
            rows[stamp] = close
    return [{"date": stamp, "close": rows[stamp]} for stamp in sorted(rows)]


def company_disclosure(symbol: str, market: str):
    config = economics_config()
    policy = config["company_profile"].get(market.lower())
    if not policy:
        return {}, ""
    parsed = parse_symbol(symbol, stock_only=True)
    code = parsed.code if market == "HK" else parsed.qualified.upper()
    page = policy["page"].format(code=code)
    response = _http_get(
        policy["endpoint"],
        params={"code": code},
        headers={"Referer": page.split("#", 1)[0]},
        timeout=config["defaults"]["read_seconds"],
    )
    response.raise_for_status()
    check()
    document = response.json()
    if market == "HK":
        record = {**(document.get("gszl") or {}), **(document.get("zqzl") or {})}
    else:
        record = {**(document.get("jbzl") or [{}])[0], **(document.get("fxxg") or [{}])[0]}
    values = {label: record.get(key) for label, key in policy["fields"].items()}
    return values, page
