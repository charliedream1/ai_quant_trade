"""Listing-specific public records used before CLI extraction."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256

from src.core.exceptions import BusinessError
from src.data import DataSourceManager
from src.data.market_reference import company_disclosure
from src.data.symbols import parse_symbol

from .config import config


def public_records(request):
    policy = config()["reference_sources"]
    symbol, market = request["symbol"], request["market"]
    current = request["as_of"] == date.today().isoformat()
    readers = {}
    if current:
        readers = {"profile": lambda: company_disclosure(symbol, market)}
    if market == "CN":
        parsed = parse_symbol(symbol, stock_only=True)
        provider = DataSourceManager(market=market)
        readers["filings"] = lambda: issuer_filings(provider, parsed.code)
        if current:
            readers.update(
                boards=lambda: provider._stock_boards(parsed.qualified),
                capital=lambda: provider._get_json(policy["shareholder_endpoint"], {"code": parsed.qualified}),
                operations=lambda: provider._get_json(policy["operations_endpoint"], {"code": parsed.qualified}),
                news=lambda: provider.stock_news_items(parsed.qualified),
            )
    results = {}
    with ThreadPoolExecutor(max_workers=policy["discovery_workers"]) as executor:
        jobs = {key: executor.submit(reader) for key, reader in readers.items()}
        for key, job in jobs.items():
            try:
                results[key] = job.result()
            except (BusinessError, OSError, RuntimeError, TypeError, ValueError):
                continue
    return listing_records(request, results)


def issuer_filings(provider, code):
    policy = config()["reference_sources"]
    response = provider._get_json(
        policy["filings_endpoint"],
        {
            "sr": -1,
            "page_size": policy["filings_page_size"],
            "page_index": 1,
            "ann_type": "A",
            "client_source": "web",
            "stock_list": code,
            "f_node": 0,
            "s_node": 0,
        },
    )
    return [
        row
        for row in (response.get("data") or {}).get("list", [])
        if any(item.get("stock_code") == code for item in row.get("codes", []))
    ]


def listing_records(request, results):
    policy = config()["reference_sources"]
    endpoint = request["symbol"]
    rows = []

    def add(kind, value, url, text, *, published_at=None, report_period=None):
        if not value or not url or not text:
            return
        identity = sha256(value.strip().casefold().encode()).hexdigest()[:16]
        node_type = {
            "control": "company",
            "reported_shareholder": "institution",
            "fund_holding": "fund",
            "issuer_filing": "event",
            "news_mention": "event",
            "operates_in": "region",
        }.get(kind, kind)
        code = f"{node_type}:{identity}"
        outward = kind in {"product", "operates_in"}
        rows.append(
            {
                "title": value,
                "text": text,
                "url": url,
                "published_at": published_at,
                "report_period": report_period,
                "node": {"id": code, "name": value, "type": node_type},
                "edge": {
                    "relation_type": kind,
                    "classification": "stated",
                    "source": endpoint if outward else code,
                    "target": code if outward else endpoint,
                    "description": text,
                },
            }
        )

    fields, url = results.get("profile", ({}, ""))
    if fields.get("所属行业") and not (results.get("boards") or {}).get("industry"):
        industry = fields["所属行业"]
        add("industry", industry, url, industry)
    about = fields.get("公司简介") or ""
    for match in re.finditer(policy["controls_pattern"], about):
        add("control", match.group(1), url, match.group(0))

    if request["market"] == "CN":
        parsed = parse_symbol(endpoint, stock_only=True)
        qualified = parsed.qualified
        boards = results.get("boards") or {}
        limit = policy["reference_rows"]
        for kind, entries in (
            ("industry", [boards.get("industry")]),
            ("concept", boards.get("concepts", [])),
            ("index", boards.get("indices", [])),
        ):
            for row in entries[:limit]:
                if row:
                    add(kind, row["name"], policy["boards_url"].format(qualified=qualified), row["name"])
        add_capital(add, request, results.get("capital") or {}, qualified, policy)
        operation_rows = (results.get("operations") or {}).get("zygcfx") or []
        for code, node_type in policy["operations_types"].items():
            matching = [
                row
                for row in operation_rows
                if str(row.get("MAINOP_TYPE")) == code and date_in_window(str(row.get("REPORT_DATE", ""))[:10], request)
            ]
            latest = max((row["REPORT_DATE"] for row in matching), default="")
            for row in [item for item in matching if item["REPORT_DATE"] == latest][:limit]:
                value = row.get("ITEM_NAME")
                if not value:
                    continue
                kind = "product" if node_type == "product" else "operates_in"
                ratio = row.get("MBI_RATIO")
                detail = f"{value} | {latest[:10]}"
                if isinstance(ratio, (int, float)) and 0 <= ratio <= 1:
                    detail += f" | {ratio:.2%}"
                add(
                    kind, value, policy["operations_url"].format(qualified=qualified), detail, report_period=latest[:10]
                )
        filings = [
            row for row in results.get("filings", []) if date_in_window(str(row.get("notice_date", ""))[:10], request)
        ]
        for row in filings[:limit]:
            article = str(row.get("art_code") or "")
            title = row.get("title")
            if article.isalnum() and title:
                add(
                    "issuer_filing",
                    title,
                    policy["filing_url"].format(code=parsed.code, article=article),
                    title,
                    published_at=row["notice_date"][:10],
                )
        name = request["company_name"]
        for row in [
            item
            for item in results.get("news", [])
            if name in str(item.get("title", "")) and date_in_window(str(item.get("published_at", ""))[:10], request)
        ][:limit]:
            add("news_mention", row["title"], row.get("url"), row["title"], published_at=row["published_at"][:10])
    return rows


def add_capital(add, request, capital, qualified, policy):
    url = policy["shareholder_url"].format(qualified=qualified)
    limit = policy["reference_rows"]
    for row in capital.get("sdgd", [])[:limit]:
        name, stamp = str(row.get("HOLDER_NAME") or ""), str(row.get("END_DATE") or "")[:10]
        if not date_in_window(stamp, request):
            continue
        ratio = row.get("HOLD_NUM_RATIO")
        text = f"{name} | {stamp} | #{row['HOLDER_RANK']}"
        if isinstance(ratio, (float, int)) and 0 <= ratio <= 100:
            text += f" | {ratio:.2f}%"
        add("reported_shareholder", name, url, text, report_period=stamp)
    funds = [
        row
        for row in capital.get("jjcg", [])
        if is_direct_etf(str(row.get("HOLDER_NAME") or ""), policy)
        and date_in_window(str(row.get("REPORT_DATE") or "")[:10], request)
    ]
    for row in funds[:limit]:
        stamp = row["REPORT_DATE"][:10]
        name = row["HOLDER_NAME"]
        add("fund_holding", name, url, f"{name} | {stamp} | {row.get('FUND_CODE') or ''}", report_period=stamp)


def date_in_window(value, request):
    try:
        observed = date.fromisoformat(value or "")
    except ValueError:
        return False
    end = date.fromisoformat(request["as_of"])
    return end - timedelta(days=request.get("lookback_days", config()["limits"]["lookback_days"])) <= observed <= end


def is_direct_etf(name, policy):
    return bool(
        re.search(policy["portfolio_name"], name, re.IGNORECASE)
        and not re.search(policy["feeder_name"], name, re.IGNORECASE)
    )
