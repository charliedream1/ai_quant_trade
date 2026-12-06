"""Authenticated full-page market and company report tools."""

from datetime import date, timedelta
from hashlib import sha256
from math import isfinite
from pathlib import Path
from subprocess import SubprocessError
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from src.agent.cli_catalog import catalog_config, discover, preferred_model, require_free_workbuddy_model
from src.agent.composer_config import composer_config, default_cli_backend
from src.agent.providers.native import executable, version
from src.core.config import get_settings
from src.core.page_work import PageWork, context
from src.core.task_control import lease_alive
from src.core.workspace_config import workspace_config as research_ui
from src.data.manager import REQUEST_MARKET
from src.data.security_master import SecurityMasterService
from src.engine.insights.page_analysis import cancel, start
from src.engine.insights.research_workspace import collect_workspace, guide_preset, market_today, workspace_config
from src.engine.insights.research_workspace_storage import JOB_STORAGE, output_root, research_storage
from src.engine.insights.store import InsightStore
from src.engine.market.model_graph.generation import check_workbuddy_login, workbuddy_paths

router = APIRouter(prefix="/research-analysis", tags=["Research analysis"])
page_router = APIRouter()
Owner = Annotated[str, Header(alias="X-Research-Workspace", pattern=r"^[a-f0-9]{32}$")]
Provider = Literal["codex", "workbuddy"]
Scope = Literal["market", "stock"]
Market = Literal["CN", "HK", "US"]
ASSETS = Path(__file__).resolve().parents[2] / "frontend" / "assets"


class ReportRequest(BaseModel):
    scope: Scope
    task: str = Field(max_length=60)
    market: Market
    symbol: str = Field(default="", max_length=48)
    backend: Provider = cast(Provider, default_cli_backend())
    model: str = Field(default="", max_length=120, pattern=r"^(?:[a-zA-Z0-9][a-zA-Z0-9._:/+ -]*)?$")
    effort: str = Field(default="", max_length=10)
    permission: str = Field(default="read-only", max_length=20)
    start_date: date
    end_date: date
    directory: str = Field(default="", max_length=160)
    language: Literal["en", "zh"] = "zh"


@page_router.get("/app/research-analysis/", include_in_schema=False)
def analysis_page(request: Request):
    from html import escape

    template = (ASSETS / "research_analysis.html").read_text(encoding="utf-8")
    revision = sha256((ASSETS / "research_analysis.js").read_bytes()).hexdigest()[:16]
    style_revision = sha256((ASSETS / "research_analysis.css").read_bytes()).hexdigest()[:16]
    base = request.scope.get("root_path", "").rstrip("/")
    return HTMLResponse(
        template.replace("__APP_BASE__", escape(base, quote=True))
        .replace("__API_PREFIX__", escape(request.app.state.research_api_prefix, quote=True))
        .replace("__APP_THEME__", escape(get_settings().ui_theme, quote=True))
        .replace("__SCRIPT_REVISION__", revision)
        .replace("__STYLE_REVISION__", style_revision)
        .replace("__REQUEST_TIMEOUT__", str(workspace_config()["limits"]["request_timeout_ms"]))
        .replace("__RISK_ZH__", escape(research_ui()["risk_notice"]["zh"]))
        .replace("__RISK_EN__", escape(research_ui()["risk_notice"]["en"], quote=True)),
        headers={"Cache-Control": "no-store", "Referrer-Policy": "same-origin"},
    )


@router.get("/settings")
def analysis_settings(market: Market = "CN", scope: Scope = "market"):
    cfg = workspace_config()
    today = market_today(market)
    try:
        root, storage_error = str(output_root(cfg["storage"])), ""
    except ValueError as exc:
        root, storage_error = "", str(exc)
    return {
        "tasks": {key: value for key, value in cfg["presets"].items() if value["scope"] == scope},
        "start_date": today - timedelta(days=cfg["limits"]["default_days"] - 1),
        "end_date": today,
        "root": root,
        "storage_error": storage_error,
        "poll_ms": cfg["limits"]["poll_ms"],
        "default_backend": default_cli_backend(),
        "account_usage_links": cfg["account_usage_links"],
    }


@router.get("/catalog/{backend}")
def analysis_catalog(backend: Provider, refresh: bool = False):
    cfg = workspace_config()
    status = "ready"
    try:
        if backend == "codex":
            status = "ready" if executable(backend) and version(backend) else "missing"
        else:
            installation, authentication, _ = workbuddy_paths()
            status = "auth_required"
            check_workbuddy_login(installation, authentication)
            status = "ready"
    except (OSError, ValueError, SubprocessError):
        if status != "auth_required":
            status = "launch_failed" if backend == "codex" else "missing"
    try:
        catalog = discover(backend, refresh)
    except (OSError, SubprocessError):
        catalog = {"status": "failed", "rows": []}
    return {
        "status": status,
        "catalog_status": catalog["status"],
        "rows": catalog["rows"],
        "default_model": preferred_model(catalog, backend),
        "manual": backend in catalog_config()["manual_backends"],
        "efforts": composer_config()["backends"][backend]["efforts"],
        "permissions": cfg["permissions"][backend],
    }


def validate_controls(payload, preset):
    cfg = workspace_config()
    if not preset or preset["scope"] != payload.scope:
        raise ValueError("Unknown report type for this page.")
    if payload.end_date < payload.start_date or payload.end_date > market_today(payload.market):
        raise ValueError("Choose an ordered date range that ends on or before today.")
    if (payload.end_date - payload.start_date).days >= cfg["limits"]["max_days"]:
        raise ValueError("Choose a shorter analysis date range.")
    if payload.permission not in cfg["permissions"][payload.backend]:
        raise ValueError("The selected CLI does not support this permission.")
    if payload.effort not in composer_config()["backends"][payload.backend]["efforts"]:
        raise ValueError("The selected CLI does not support this reasoning effort.")
    if payload.model:
        catalog = discover(payload.backend)
        row = next((item for item in catalog["rows"] if item["id"] == payload.model), None)
        if row and row.get("efforts") is not None and payload.effort and payload.effort not in row["efforts"]:
            raise ValueError("The selected model does not support this reasoning effort.")


@router.post("/runs", status_code=202)
def create_report(payload: ReportRequest, owner: Owner):
    market_token = REQUEST_MARKET.set(payload.market)
    try:
        preset = guide_preset(payload.task)
        validate_controls(payload, preset)
        storage = research_storage(workspace_config()["storage"], payload.directory)
        if payload.scope == "stock":
            selected = SecurityMasterService().resolve(payload.symbol, payload.market)
            if not selected:
                raise ValueError("Choose a valid security in Stock Analysis.")
            symbol = selected["symbol"]
        else:
            symbol = ""
        provider = {
            "backend": payload.backend,
            "model_name": payload.model or (require_free_workbuddy_model() if payload.backend == "workbuddy" else ""),
            "reasoning_effort": payload.effort,
            "access_mode": payload.permission,
            "language": payload.language,
            "start_date": payload.start_date.isoformat(),
            "end_date": payload.end_date.isoformat(),
            "market_timezone": workspace_config()["market_zones"][payload.market],
            "_workspace_owner": owner,
        }
        token = JOB_STORAGE.set(storage)
        try:
            with context(PageWork(owner, 1)):
                run = start(
                    payload.task, provider, {"symbol": symbol}, collect=collect_workspace, publish=storage.publish
                )
        finally:
            JOB_STORAGE.reset(token)
    except (ValueError, OSError) as exc:
        raise HTTPException(
            422, str(exc) if isinstance(exc, ValueError) else "Unable to prepare report storage."
        ) from exc
    finally:
        REQUEST_MARKET.reset(market_token)
    return public_run(run)


def public_run(run):
    request = {key: value for key, value in run["request"].items() if not key.startswith("_")}
    return {key: value for key, value in run.items() if key in {"run_id", "status", "title", "created_at"}} | {
        "request": request,
    }


def owned_run(store, identifier, owner):
    try:
        row = store.detail(identifier)
    except ValueError as exc:
        raise HTTPException(404, "Report not found.") from exc
    if row["request"].get("_workspace_owner") != owner:
        raise HTTPException(404, "Report not found.")
    return row


@router.get("/runs")
def report_history(owner: Owner, scope: Scope, market: Market, symbol: str = ""):
    store = InsightStore()
    runs = store.history(
        workspace_config()["limits"]["history"], owner=owner, market=market, symbol=symbol if scope == "stock" else ""
    )
    return [public_run(run) for run in runs]


@router.get("/runs/{identifier}")
def report_status(identifier: str, owner: Owner):
    from src.core.redaction import redact_text

    store = InsightStore()
    row = owned_run(store, identifier, owner)
    if row["status"] == "running" and not lease_alive("insight", identifier):
        latest = owned_run(store, identifier, owner)
        row = {**latest, "status": "interrupted"} if latest["status"] == "running" else latest
    recorded = store.events(identifier)
    events = [
        {"kind": item["kind"], "text": redact_text(item["text"]), "time": item["time"]}
        for item in recorded
        if item["kind"] in {"stage", "tool", "artifact", "error", "cancellation", "skill", "process", "usage", "cli"}
    ]
    return {**public_run(row), "events": events, "reported_usage": _reported_usage(recorded)}


def _reported_usage(events):
    calls = [event["data"] for event in events if event["kind"] == "usage" and isinstance(event.get("data"), dict)]
    tokens: dict[str, int] = {}
    amounts = [row.get("reported_cost") for row in calls]
    for row in calls:
        for key, value in (row.get("tokens") or {}).items():
            if key.endswith("_tokens") and type(value) is int and value >= 0:
                tokens[key] = tokens.get(key, 0) + value
    usd = (
        sum(amounts)
        if amounts and all(type(value) in (int, float) and isfinite(value) and value >= 0 for value in amounts)
        else None
    )
    return {"calls": len(calls), "tokens": tokens, "reported_usd": usd}


@router.post("/runs/{identifier}/cancel")
def cancel_report(identifier: str, owner: Owner):
    owned_run(InsightStore(), identifier, owner)
    return {"status": cancel(identifier)}


@router.get("/runs/{identifier}/html")
def report_html(identifier: str, owner: Owner):
    store = InsightStore()
    row = owned_run(store, identifier, owner)
    if row["status"] not in {"partial", "completed"}:
        raise HTTPException(404, "Report not available.")
    return FileResponse(
        store.artifact(identifier, "report.html"),
        filename="report.html",
        media_type="text/html; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "no-store",
        },
    )
