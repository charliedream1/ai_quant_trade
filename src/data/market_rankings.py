"""Public stock rankings and A-share trading disclosures."""

import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from src.core.config import PROJECT_ROOT
from src.core.page_work import check

from .eastmoney import EastmoneyDataSource, _cached, _http_get, _optional_number


@lru_cache(maxsize=1)
def ranking_policy():
    return yaml.safe_load((PROJECT_ROOT / "egs/config/data/market_rankings.yaml").read_text(encoding="utf-8"))


_QUOTE_FIELDS = {
    "symbol": "f12",
    "name": "f14",
    "price": "f2",
    "change_pct": "f3",
    "amount": "f6",
    "amplitude": "f7",
    "turnover": "f8",
    "relative_volume": "f10",
}


def _rows(payload):
    rows = payload.get("diff") or []
    return list(rows.values()) if isinstance(rows, dict) else rows


def stock_rankings(market, ranking, board="", as_of=""):
    cfg = ranking_policy()
    if market not in cfg["market_scopes"] or ranking not in cfg["rankings"]:
        raise ValueError("Unknown stock ranking scope")
    if board and (market != "CN" or not re.fullmatch(r"BK\d{4}", board)):
        raise ValueError("Choose an A-share industry or concept board")
    if ranking in {"disclosure", "limit_up", "limit_down"}:
        if market != "CN":
            return {"status": "unsupported", "rows": []}
        as_of = date.fromisoformat(as_of).isoformat() if as_of else ""
        load = (
            (lambda: _disclosures(board, as_of))
            if ranking == "disclosure"
            else (lambda: _limit_pool(ranking.removeprefix("limit_"), board, as_of))
        )
    else:
        load = lambda: _quotes(market, ranking, board)  # noqa: E731
    return _cached(
        f"stock-rankings:{market}:{ranking}:{board}:{as_of}",
        cfg["cache_seconds"],
        "rankings",
        "Eastmoney / Sina public rankings",
        load,
        allow_stale=False,
    )


def _quotes(market, ranking, board):
    cfg = ranking_policy()
    order = cfg["rankings"][ranking]
    params = {
        "pn": 1,
        "pz": cfg["page_size"],
        "po": 0 if order.get("ascending") else 1,
        "np": 1,
        "fltt": 2,
        "invt": 2,
        "fid": order["eastmoney"],
        "fs": f"b:{board}" if board else cfg["market_scopes"][market],
        "fields": ",".join([*_QUOTE_FIELDS.values(), "f124"]),
    }
    try:
        payload = EastmoneyDataSource()._get_json(cfg["quote_endpoint"], params).get("data") or {}
        rows = _rows(payload)
        if not rows:
            raise ValueError("Empty quote response")
    except (OSError, RuntimeError, ValueError):
        if market == "CN" and not board and order.get("sina"):
            return _sina_quotes(ranking, order)
        raise
    valid = []
    for row in rows:
        record: dict[str, Any] = {name: _optional_number(row.get(field)) for name, field in _QUOTE_FIELDS.items()}
        record.update(symbol=str(row.get("f12") or ""), name=str(row.get("f14") or ""), timestamp=row.get("f124"))
        valid.append(record)
    return _ranked(valid, ranking, order, "Eastmoney", payload.get("total"))


def _sina_quotes(ranking, order):
    cfg = ranking_policy()
    response = _http_get(
        cfg["sina_endpoint"],
        params={
            "page": 1,
            "num": cfg["page_size"],
            "sort": order["sina"],
            "asc": int(bool(order.get("ascending"))),
            "node": "hs_a",
        },
        timeout=EastmoneyDataSource().timeout,
    )
    response.raise_for_status()
    values = response.json()
    if not isinstance(values, list):
        raise ValueError("Invalid Sina ranking response")
    rows = [
        {
            "symbol": row["code"],
            "name": row["name"],
            "price": _optional_number(row.get("trade")),
            "change_pct": _optional_number(row.get("changepercent")),
            "amount": _optional_number(row.get("amount")),
            "turnover": _optional_number(row.get("turnoverratio")),
        }
        for row in values
    ]
    return _ranked(rows, ranking, order, "Sina Finance", None)


def _ranked(rows, ranking, order, source, universe):
    measure = {"gainers": "change_pct", "decliners": "change_pct"}.get(ranking, ranking)
    selected = [row for row in rows if row["symbol"] and row.get(measure) is not None]
    if ranking == "gainers":
        selected = [row for row in selected if row[measure] > 0]
    if ranking == "decliners":
        selected = [row for row in selected if row[measure] < 0]
    selected.sort(key=lambda row: row[measure], reverse=not order.get("ascending"))
    return {"status": "ready", "rows": selected, "source": source, "universe": universe}


def _disclosures(board, as_of):
    cfg = ranking_policy()
    provider = EastmoneyDataSource()
    params = {
        "reportName": cfg["disclosure_report"],
        "columns": "ALL",
        "source": "WEB",
        "client": "WEB",
        "sortColumns": "TRADE_DATE,BILLBOARD_NET_AMT",
        "sortTypes": "-1,-1",
        "pageSize": cfg["page_size"],
    }

    def page(number, stamp):
        check()
        query = {**params, "pageNumber": number}
        if stamp:
            query["filter"] = f"(TRADE_DATE='{stamp}')"
        return provider._get_json(cfg["disclosure_endpoint"], query).get("result") or {}

    if not as_of:
        latest = page(1, "").get("data") or []
        if not latest:
            return {"status": "ready", "rows": [], "source": "Eastmoney"}
        as_of = date.fromisoformat(latest[0]["TRADE_DATE"][:10]).isoformat()
    result = page(1, as_of)
    rows = list(result.get("data") or [])
    pages = int(result.get("pages") or 1)
    for number in range(2, min(pages, cfg["disclosure_pages"]) + 1):
        rows.extend(page(number, as_of).get("data") or [])
    if board:
        candidates = _disclosure_members(provider, board, rows)
        rows = [row for row in rows if row.get("SECURITY_CODE") in candidates]
    return {
        "status": "ready",
        "rows": [_disclosure_row(row) for row in rows],
        "date": as_of,
        "source": "Eastmoney",
        "partial": pages > cfg["disclosure_pages"],
    }


def _limit_pool(direction, board, as_of):
    cfg = ranking_policy()
    policy = cfg["limit_pool"]
    spec = policy[direction]
    provider = EastmoneyDataSource()
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    selected = (
        [date.fromisoformat(as_of)]
        if as_of
        else [
            today - timedelta(days=offset)
            for offset in range(policy["lookback_days"])
            if (today - timedelta(days=offset)).weekday() < 5
        ]
    )

    def fetch(day, page):
        check()
        return (
            provider._get_json(
                policy["endpoint"] + "/" + spec["path"],
                {
                    "ut": policy["public_client"],
                    "dpt": "wz.ztzt",
                    "date": day.strftime("%Y%m%d"),
                    "Pageindex": page,
                    "pagesize": cfg["page_size"],
                    "sort": spec["sort"],
                },
                referer=policy["referer"],
            ).get("data")
            or {}
        )

    for day in selected:
        payload = fetch(day, 0)
        if str(payload.get("qdate")) != day.strftime("%Y%m%d"):
            continue
        rows = list(payload.get("pool") or [])
        count = int(payload.get("tc") or 0)
        if board:
            pages = (count + cfg["page_size"] - 1) // cfg["page_size"]
            for index in range(1, min(pages, cfg["disclosure_pages"])):
                rows.extend(fetch(day, index).get("pool") or [])
            members = _disclosure_members(provider, board, [{"SECURITY_CODE": row.get("c")} for row in rows])
            rows = [row for row in rows if row.get("c") in members]
        results = []
        for row in rows[: cfg["page_size"]]:
            price = _optional_number(row.get("p"))
            results.append(
                {
                    "symbol": str(row.get("c") or ""),
                    "name": row.get("n"),
                    "price": price / policy["price_scale"] if price is not None else None,
                    "amount": _optional_number(row.get("amount")),
                    "change_pct": _optional_number(row.get("zdp")),
                    "turnover": _optional_number(row.get("hs")),
                    "industry": row.get("hybk"),
                }
            )
        return {
            "status": "ready",
            "rows": results,
            "date": day.isoformat(),
            "source": "Eastmoney",
            "universe": count,
            "partial": bool(board and count > cfg["page_size"] * cfg["disclosure_pages"]),
        }
    return {"status": "ready", "rows": [], "source": "Eastmoney"}


def _disclosure_members(provider, board, disclosures):
    cfg = ranking_policy()
    wanted = {row.get("SECURITY_CODE") for row in disclosures}
    members: set[str] = set()
    number = 1
    while wanted - members:
        check()
        result = (
            provider._get_json(
                cfg["quote_endpoint"],
                {
                    "fs": f"b:{board}",
                    "pn": number,
                    "pz": cfg["page_size"],
                    "np": 1,
                    "fields": "f12",
                },
            ).get("data")
            or {}
        )
        values = _rows(result)
        members.update(row.get("f12") for row in values)
        if not values or number * cfg["page_size"] >= int(result.get("total") or len(values)):
            break
        number += 1
    return members


def _disclosure_row(row):
    venue = str(row.get("SECUCODE") or "").partition(".")[2]
    return {
        "symbol": row.get("SECURITY_CODE"),
        "name": row.get("SECURITY_NAME_ABBR"),
        "exchange": venue,
        "reason": row.get("EXPLAIN"),
        "buy_amount": _optional_number(row.get("BILLBOARD_BUY_AMT")),
        "sell_amount": _optional_number(row.get("BILLBOARD_SELL_AMT")),
        "net_amount": _optional_number(row.get("BILLBOARD_NET_AMT")),
        "source_url": ranking_policy()["disclosure_sources"].get(venue, ""),
    }
