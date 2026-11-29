"""Quote-based execution of orders under a frozen paper-account policy."""

from datetime import datetime
from math import isfinite
from zoneinfo import ZoneInfo

from src.core.exceptions import BusinessError, ErrorCode
from src.core.repository import json_loads
from src.core.timeutil import utc_now
from src.engine.execution.config import cost_config, resolve_costs
from src.engine.execution.costs import order_fee, slipped_price
from src.engine.execution.hong_kong import dated_policy


def account_costs(market, override=None):
    cfg = cost_config()
    base = cfg["paper_defaults"][market]
    if override is not None and not isinstance(override, dict):
        raise BusinessError(ErrorCode.INVALID_PARAM, "执行配置必须为对象")
    overrides = dict(override or {})
    if overrides.get("profile") == "inherit":
        overrides.pop("profile")
    policy = resolve_costs({**base, **overrides})
    if policy["market"] != market or policy["currency"] != cfg["paper_currencies"][market]:
        raise BusinessError(ErrorCode.INVALID_PARAM, "费用方案的市场和币种须与账户一致")
    if policy["settlement_sessions"] > 1:
        raise BusinessError(ErrorCode.INVALID_PARAM, "手动模拟账户支持当日或下一交易日可卖")
    return policy


def account_day(policy, stamp=None):
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else utc_now()
    return moment.astimezone(ZoneInfo(policy["timezone"])).date().isoformat()


def fill_terms(account, symbol, quote, quantity, buy, limit=None):
    policy = json_loads(account["execution_costs"], {})
    legacy = not policy
    policy = policy or resolve_costs(cost_config()["paper_legacy"]["settings"])
    day = account_day(policy)
    if account["market"] == "HK":
        policy = dated_policy(symbol, day, policy)
        if limit is not None and slipped_price(limit, buy, {**policy, "slippage_mode": "none"}) != limit:
            raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, "HK order price is off the dated tick grid")
    if not legacy and quantity % policy["lot_size"]:
        message = (
            "HK quantity must be an integral board lot" if account["market"] == "HK" else "委托数量须符合证券交易单位"
        )
        raise BusinessError(ErrorCode.PAPER_ORDER_REJECTED, message)
    reference = float(quote["latest_price"])
    if not isfinite(reference) or reference <= 0 or quote.get("suspended") or quote.get("tradable") is False:
        return None
    if quote.get("limit_up") is True and buy or quote.get("limit_down") is True and not buy:
        return None
    base = limit if legacy and limit is not None else reference
    price = slipped_price(base, buy, policy, limit=limit)
    if price is None:
        return None
    fees, _ = order_fee(policy, price * quantity, buy, day)
    return price, {**fees, "slippage": abs(price - base) * quantity, "reference_price": base}
