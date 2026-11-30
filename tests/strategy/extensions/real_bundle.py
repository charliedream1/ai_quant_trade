"""Build a source-linked annual-only research sample without synthetic prices."""

import json
import re
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from bs4 import BeautifulSoup

from tests.strategy.extensions.real_sources import download


def distributions(cfg: dict, cache: Path) -> dict:
    result = {}
    for symbol in cfg["etf_symbols"] + cfg["sector_etfs"]:
        url = "https://fundf10.eastmoney.com/fhsp_" + symbol + ".html"
        raw = download(url, cache / (symbol + "-actions.html"), cfg["timeout_seconds"])
        tables = BeautifulSoup(raw, "html.parser").find_all("table")
        events = []
        for table in tables:
            heading = table.find("tr").get_text(" ", strip=True)
            for row in table.find_all("tr")[1:]:
                cells = [cell.get_text(strip=True) for cell in row.find_all("td")]
                if len(cells) != 5 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cells[2]):
                    continue
                if "每10份分红" in heading:
                    value = re.search(r"现金([\d.]+)", cells[3])
                    if value:
                        events.append(
                            {
                                "date": cells[2],
                                "pay_date": cells[4],
                                "cash": float(value[1]) / 10,
                                "available_at": cells[2] + "T08:00:00+08:00",
                                "source": url,
                                "availability_policy": "Ex-date ledger reconstruction; announcement time unverified",
                            }
                        )
                elif "拆分" in heading and cfg["history_start"] <= cells[1] <= cfg["end_date"]:
                    raise ValueError("Actual split requires an original implementation notice")
        result[symbol] = events
    for symbol in cfg["stock_symbols"]:
        url = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_SHAREBONUS_DET&columns=ALL&pageSize=100&filter=(SECURITY_CODE%3D%22"
            + symbol
            + "%22)"
        )
        raw = download(url, cache / (symbol + "-actions.json"), cfg["timeout_seconds"])
        events = []
        for row in json.loads(raw)["result"]["data"]:
            day = str(row.get("EX_DIVIDEND_DATE") or "")[:10]
            if not day or not cfg["history_start"][:4] <= day[:4] <= cfg["end_date"][:4]:
                continue
            if row.get("BONUS_IT_RATIO") and cfg["history_start"] <= day <= cfg["end_date"]:
                raise ValueError("Actual split needs explicit entitlement evidence")
            events.append(
                {
                    "date": day,
                    "pay_date": day,
                    "cash": float(row.get("PRETAX_BONUS_RMB") or 0) / 10,
                    "available_at": row["NOTICE_DATE"][:10] + "T23:59:59+08:00",
                    "source": url,
                    "availability_policy": "Implementation notice date; stock cash payment on ex-date",
                }
            )
        result[symbol] = events
    for correction in cfg["action_corrections"]:
        symbol, day = correction["symbol"], correction["date"]
        result[symbol] = [
            event for event in result[symbol] if event["date"] not in {day, correction.get("replaces_date")}
        ]
        result[symbol].append(
            {
                "date": day,
                "pay_date": correction["pay_date"],
                "cash": correction["gross_cash_per_share"],
                "available_at": correction["published_at"],
                "source": correction["url"],
                "correction": correction["reason"],
            }
        )
    return result


def financial_records(symbol: str, cfg: dict, rows: list, actions: list, calendar: list) -> list:
    values = cfg["financial_values"][symbol]
    filing = cfg["filings"][symbol]
    publication = filing["publication_date"] + "T23:59:59+08:00"
    result = []
    for row in rows:
        day = row["date"]
        if day < filing["publication_date"]:
            continue
        earliest = (date.fromisoformat(day) - timedelta(days=365)).isoformat()
        cash = sum(event["cash"] for event in actions if earliest < event["date"] <= day)
        cap = row["close"] * values["shares"]
        result.append(
            {
                "id": symbol + "-FY2023-valuation-" + day,
                "report_period": "2023-12-31",
                "published_at": publication,
                "vintage_at": publication,
                "available_at": day + "T23:59:59+08:00",
                "source": filing["url"] + "; original annual-only ratios and lagged raw market valuation",
                "url": filing["url"],
                "historical_pit_eligible": True,
                "currency": "CNY",
                "unit": "ratio",
                "values": {
                    "roe": values["roe"],
                    "cashflow_to_assets": values["operating_cash"] / values["assets"],
                    "debt_to_assets": values["liabilities"] / values["assets"],
                    "earnings_yield": values["parent_profit"] / cap,
                    "book_to_price": values["parent_equity"] / cap,
                    "dividend_yield": cash / row["close"],
                    "dividend_coverage": values["parent_profit"] / values["shares"] / cash if cash else 0,
                },
            }
        )
    return result


def bundle(cfg: dict, history: dict, actions: dict, symbols: list) -> dict:
    result = {
        "market": "CN",
        "source": "Actual Tencent raw daily bars; original CNinfo FY2023 PDFs; declared sample assumptions",
        "is_mock": False,
        "price_basis": "raw",
        "history": {},
        "metadata": {},
        "cash_rates": [],
    }
    stamp = cfg["history_start"] + "T08:00:00+08:00"
    for symbol in symbols:
        rows = deepcopy(history[symbol])
        for row in rows:
            row["corporate_actions"] = [
                {
                    "id": symbol + "-" + event["date"],
                    "type": "cash_dividend",
                    "net_cash_per_share": event["cash"],
                    "pay_date": event["pay_date"],
                    "available_at": event["available_at"],
                    "source": event["source"],
                }
                for event in actions[symbol]
                if event["date"] == row["date"] and event["cash"]
            ]
        stock = symbol in cfg["stock_symbols"]
        sector = cfg["filings"][symbol]["sector"] if stock else cfg["asset_classes"][symbol]
        meta = {
            "asset_class": "equity" if stock else cfg["asset_classes"][symbol],
            "asset_type": "stock" if stock else "etf",
            "source": "Declared conservative sample eligibility and settlement assumptions; not a certified security master",
            "available_at": stamp,
            "listed_at": cfg["history_start"],
            "lot_size": 100,
            "tick_size": 0.01 if stock else 0.001,
            "settlement_sessions": 1,
            "sector_history": [
                {
                    "sector": sector,
                    "effective_from": cfg["history_start"],
                    "available_at": stamp,
                    "source": "Declared fixed research taxonomy; original annual business description for stocks",
                }
            ],
        }
        if stock:
            meta["financials"] = financial_records(symbol, cfg, rows, actions[symbol], history[cfg["calendar_symbol"]])
            # Estimate beta from the completed warmup; no future observations enter the risk inputs.
            own = np.array([row["close"] for row in rows if row["date"] < cfg["start_date"]])[-121:]
            index = np.array(
                [row["close"] for row in history[cfg["calendar_symbol"]] if row["date"] < cfg["start_date"]]
            )[-121:]
            x, y = np.diff(index) / index[:-1], np.diff(own) / own[:-1]
            beta = float(np.cov(y, x, ddof=1)[0, 1] / np.var(x, ddof=1))
            meta["benchmark_weights"] = [
                {
                    "benchmark_id": cfg["benchmark_id"],
                    "effective_from": cfg["start_date"],
                    "available_at": cfg["start_date"] + "T08:00:00+08:00",
                    "source": cfg["benchmark_policy"],
                    "weight": 1 / len(symbols),
                    "beta": beta,
                    "size_exposure": float(np.log(cfg["financial_values"][symbol]["shares"] * own[-1])),
                }
            ]
        result["history"][symbol], result["metadata"][symbol] = rows, meta
    return result
