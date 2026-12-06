"""Read explicit ownership statements from dated issuer financial notes."""

import re
from datetime import date
from io import BytesIO
from urllib.parse import urlsplit

from .config import config


def publication_date(url):
    policy = config()["official_disclosures"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != policy["host"]:
        return None
    match = re.fullmatch(policy["path"], parsed.path, re.IGNORECASE)
    try:
        return date.fromisoformat(match["date"]).isoformat() if match else None
    except ValueError:
        return None


def read_notes(content, final_url):
    from pypdf import PdfReader

    policy = config()["official_disclosures"]
    published = publication_date(final_url)
    if not published or not content.startswith(b"%PDF-"):
        raise ValueError("Issuer notes must resolve to a dated official PDF")
    parsed = PdfReader(BytesIO(content))
    if len(parsed.pages) > policy["max_pages"]:
        raise ValueError("Issuer notes exceed the graph page budget")
    pages = (page.extract_text() or "" for page in parsed.pages)
    issuer, period, claims = control_claims(pages)
    return {"title": issuer, "report_period": period, "published_at": published, "claims": claims}


def company_key(value):
    return re.sub(r"\s+", "", value.translate(str.maketrans("（）", "()")))


def control_claims(pages):
    policy = config()["official_disclosures"]
    pattern = policy["company_name"]
    header = re.compile(policy["header"].format(company=pattern), re.MULTILINE)
    parent_pattern = re.compile(policy["parent"].format(company=pattern))
    subsidiary_pattern = re.compile(policy["controlled"].format(company=pattern))
    issuer, period, parent = "", "", ""
    claims: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def add(source, target, kind, quote):
        key = (source, target, kind)
        if source != target and key not in seen and len(claims) < policy["max_claims_per_document"]:
            seen.add(key)
            claims.append({"source": source, "target": target, "relation_type": kind, "quote": quote})

    for page in pages:
        if match := header.search(page):
            name = company_key(match["issuer"])
            if issuer and issuer != name:
                break
            issuer, period = name, f"{match['year']}-12-31"
        if not issuer:
            continue
        if match := parent_pattern.search(page):
            parent = company_key(match["parent"])
            add(parent, issuer, "subsidiary", match[0])
        if parent:
            controller = policy["controller"].format(parent=re.escape(parent), company=pattern)
            if match := re.search(controller, page):
                add(company_key(match["controller"]), parent, "disclosed_control", match[0])
        for match in subsidiary_pattern.finditer(page):
            start = page.rfind("。", 0, match.start()) + 1
            start = max(start, match.end() - policy["excerpt_chars"])
            add(issuer, company_key(match["controlled"]), "disclosed_control", page[start : match.end()].strip())
    return issuer, period, claims
