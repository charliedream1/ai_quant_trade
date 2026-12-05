"""One valuation snapshot shared by homepage KPIs, plots and holding details."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from typing import Any

from src.core.logger import get_logger
from src.core.repository import Repository
from src.core.work_progress import progress
from src.data import DataSourceManager, current_market

from .home_config import label
from .shared_observations import shared_observation
from .view_primitives import _daily_cached, _local_now

LOG = get_logger("frontend.home")


def number(value: Any) -> float | None:
    try:
        result = float(str(value).replace(",", "").removesuffix("%"))
        return result if isfinite(result) else None
    except (TypeError, ValueError):
        return None


@dataclass
class HomeAccount:
    mode: str
    account: dict[str, Any] = field(default_factory=dict)
    holdings: list[dict[str, Any]] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    pending: int = 0
    cash: float | None = None
    total_asset: float | None = None
    total_pnl: float | None = None
    daily_pnl: float | None = None
    drawdown: float | None = None
    exposure: float | None = None
    concentration: float | None = None
    position_count: int | None = None
    profit_count: int | None = None
    loss_count: int | None = None
    flat_count: int | None = None
    unknown_count: int | None = None
    basis: str = ""
    warnings: list[str] = field(default_factory=list)
    valued_at: str = ""
    currency: str = "CNY"


def account_snapshot(mode: str, force_refresh: bool = False, on_local=None, *, selection: str = "") -> HomeAccount:
    key = ["account", mode, selection] if selection else ["account", mode]
    payload, _, _ = _daily_cached(
        ("home_account_snapshot", mode, selection),
        lambda: HomeAccount(
            **shared_observation(key, lambda: asdict(_read_account(mode, on_local, selection)), force_refresh)
        ),
        force_refresh=force_refresh,
    )
    return payload


def _read_account(mode: str, on_local=None, selection: str = "") -> HomeAccount:
    progress("Reading account records")
    repo = Repository()
    snapshot = HomeAccount(
        mode=mode,
        basis=label("paper_basis" if mode == "paper" else "live_basis"),
        valued_at=_local_now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    if mode != "paper":
        # The current live adapter reports configured capital and a CASH placeholder, not broker assets.
        snapshot.account = (
            repo.db.query_one("SELECT * FROM live_configs ORDER BY updated_at DESC, id DESC LIMIT 1") or {}
        )
        return snapshot
    kind, _, identifier = selection.partition(":")
    if kind == "portfolio" and identifier.isdigit():
        return _read_portfolio_account(repo, snapshot, int(identifier), on_local)
    snapshot.account = (
        repo.get_optional("paper_accounts", int(identifier))
        if kind == "paper" and identifier.isdigit()
        else repo.db.query_one("SELECT * FROM paper_accounts ORDER BY updated_at DESC, id DESC LIMIT 1")
    ) or {}
    snapshot.currency = snapshot.account.get("currency", {"HK": "HKD", "US": "USD"}.get(current_market(), "CNY"))
    if not snapshot.account:
        snapshot.basis = label("empty_account")
        return snapshot
    account_id = int(snapshot.account["id"])
    snapshot.history = repo.list("paper_nav_history", "account_id = ?", (account_id,), "nav_date ASC")
    snapshot.cash = number(snapshot.account.get("current_cash"))
    positions = repo.list("paper_positions", "account_id = ? AND quantity > 0", (account_id,), "symbol ASC")
    snapshot.position_count = len(positions)
    if on_local:
        on_local(snapshot)
    markets = {
        "HK" if str(row["symbol"]).upper().endswith(".HK") else "CN" if str(row["symbol"]).isdigit() else "US"
        for row in positions
    }
    manager = DataSourceManager(market=next(iter(markets)) if len(markets) == 1 else None)
    if positions:
        progress("Valuing holdings")
    for position in positions:
        snapshot.holdings.append(_value_holding(position, manager, snapshot.warnings))
    pnl_values = [number(row.get("float_pnl")) for row in snapshot.holdings]
    snapshot.position_count = len(snapshot.holdings)
    snapshot.profit_count = sum(1 for value in pnl_values if value is not None and value > 0)
    snapshot.loss_count = sum(1 for value in pnl_values if value is not None and value < 0)
    snapshot.flat_count = sum(1 for value in pnl_values if value == 0)
    snapshot.unknown_count = sum(1 for value in pnl_values if value is None)
    valid = all(row["market_value"] is not None for row in snapshot.holdings)
    if len(markets) > 1:
        valid = False
        snapshot.warnings.append("跨市场持仓尚无币种换算，总资产不作加总")
    if snapshot.cash is not None and valid:
        market_value = sum(float(row["market_value"]) for row in snapshot.holdings)
        snapshot.total_asset = snapshot.cash + market_value
        initial = number(snapshot.account.get("initial_cash"))
        snapshot.total_pnl = snapshot.total_asset - initial if initial is not None else None
        if snapshot.total_asset > 0:
            snapshot.exposure = market_value / snapshot.total_asset
            snapshot.concentration = (
                max((float(row["market_value"]) for row in snapshot.holdings), default=0) / snapshot.total_asset
            )
    _history_metrics(snapshot)
    snapshot.pending = int(
        repo.db.scalar(
            "SELECT COUNT(*) FROM paper_orders WHERE account_id = ? AND status NOT IN ('已成交', '已撤销')",
            (account_id,),
        )
        or 0
    )
    return snapshot


def _read_portfolio_account(repo, snapshot, identifier, on_local):
    from src.engine.paper.monitoring import PaperMonitoring

    loaded = PaperMonitoring(repo).account("portfolio", identifier)
    settings = PaperMonitoring(repo).settings("portfolio", identifier)
    state = loaded["state"]
    snapshot.account = {key: loaded[key] for key in ("id", "name", "updated_at")}
    snapshot.currency = {"CN": "CNY", "HK": "HKD", "US": "USD"}[settings["market"]]
    snapshot.valued_at = loaded["last_as_of"] or loaded["updated_at"]
    book = state.get("book", {})
    curve = state.get("curve", {})
    sleeves = list(book.get("sleeves", {}).values())
    positions: dict[str, dict[str, Any]] = {}
    if sleeves:
        snapshot.cash = float(book.get("reserve", 0)) + sum(float(item.get("cash", 0)) for item in sleeves)
    for sleeve in sleeves:
        for symbol, lots in sleeve.get("lots", {}).items():
            row = positions.setdefault(symbol, {"symbol": symbol, "name": symbol, "quantity": 0, "cost": 0.0})
            row["quantity"] += sum(lot["quantity"] for lot in lots)
            row["cost"] += sum(lot["cost"] for lot in lots)
    for symbol, row in positions.items():
        price = number(book.get("prices", {}).get(symbol))
        quantity, cost = row["quantity"], row.pop("cost")
        if not quantity or price is None:
            continue
        value = quantity * price
        snapshot.holdings.append(
            {
                **row,
                "latest_price": price,
                "market_value": value,
                "float_pnl": value - cost,
                "float_pnl_pct": (value / cost - 1) * 100 if cost else None,
                "updated_at": snapshot.valued_at,
                "data_source": "组合模拟账本",
            }
        )
    snapshot.position_count = len(snapshot.holdings)
    snapshot.profit_count = sum(row["float_pnl"] > 0 for row in snapshot.holdings)
    snapshot.loss_count = sum(row["float_pnl"] < 0 for row in snapshot.holdings)
    values = curve.get("equity") or []
    if values:
        snapshot.total_asset = float(values[-1])
    if snapshot.total_asset and snapshot.holdings:
        market_values = [row["market_value"] for row in snapshot.holdings]
        snapshot.exposure = sum(market_values) / snapshot.total_asset
        snapshot.concentration = max(market_values) / snapshot.total_asset
    base = sum(float(item.get("units", 0)) for item in sleeves) + float(book.get("reserve", 0))
    if base and values:
        snapshot.total_pnl = float(values[-1]) - base
        snapshot.daily_pnl = float(values[-1]) - float(values[-2] if len(values) > 1 else base)
        snapshot.history = [
            {"nav_date": day, "net_value": value / base, "total_asset": value}
            for day, value in zip(curve.get("dates", []), values, strict=False)
        ]
    if on_local:
        on_local(snapshot)
    return snapshot


def _value_holding(position: dict[str, Any], manager: DataSourceManager, warnings: list[str]) -> dict[str, Any]:
    symbol = str(position["symbol"])
    quote: dict[str, Any] = {}
    try:
        quote = manager.stock_quote(symbol)
    except Exception as exc:
        LOG.warning("home holding quote unavailable | symbol={} error={}", symbol, exc)
        warnings.append(f"{symbol} 行情不可用，估值缺失")
    price = number(quote.get("latest_price"))
    if price is not None and price <= 0:
        price = None
    if quote.get("is_stale"):
        warnings.append(f"{symbol} 使用滞后行情")
    quantity = number(position.get("quantity"))
    cost = number(position.get("avg_cost"))
    value = price * quantity if price is not None and quantity is not None else None
    pnl = value - cost * quantity if value is not None and cost is not None and quantity is not None else None
    return {
        "symbol": symbol,
        "name": quote.get("name") or position.get("name") or symbol,
        "quantity": quantity,
        "available_qty": position.get("available_qty"),
        "latest_price": price,
        "change_pct": number(quote.get("change_pct")),
        "market_value": value,
        "float_pnl": pnl,
        "float_pnl_pct": pnl / (cost * quantity) * 100 if pnl is not None and cost and quantity else None,
        "data_source": quote.get("data_source") or "行情不可用",
        "updated_at": quote.get("updated_at") or quote.get("timestamp") or "未提供",
    }


def _history_metrics(snapshot: HomeAccount) -> None:
    history = [
        row for row in snapshot.history if number(row.get("net_value")) is not None and float(row["net_value"]) > 0
    ]
    if not history:
        return
    values = [float(row["net_value"]) for row in history]
    snapshot.drawdown = values[-1] / max(values) - 1
    initial = number(snapshot.account.get("initial_cash"))
    today = _local_now().date().isoformat()
    if len(history) >= 2 and str(history[-1]["nav_date"])[:10] == today and initial is not None:
        snapshot.daily_pnl = (values[-1] - values[-2]) * initial
