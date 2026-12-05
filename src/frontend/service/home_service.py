"""Small homepage callback facade, independent of legacy custom-dashboard services."""

from src.core.repository import Repository

from .home_actions import action_rows
from .home_dashboard import (
    home_account,
    home_market,
    home_market_snapshot,
    home_news,
    home_news_bundle,
    home_operations,
    home_themes,
)
from .shared_observations import cached_observation
from .view_primitives import _normalize_account_mode


class HomeServiceMixin:
    def home_account(self, account_mode="paper", force_refresh=False, selection=""):
        return home_account(_normalize_account_mode(account_mode), force_refresh, selection)

    def home_market(self, account_mode="paper", force_refresh=False):
        return home_market(_normalize_account_mode(account_mode), force_refresh)

    def home_market_snapshot(self, account_mode="paper", force_refresh=False):
        return home_market_snapshot(_normalize_account_mode(account_mode), force_refresh)

    def home_themes(self, force_refresh=False, keyword_mode="lexical"):
        return home_themes(force_refresh, keyword_mode)

    def home_news(self, account_mode="paper", force_refresh=False):
        return home_news(_normalize_account_mode(account_mode), force_refresh)

    def home_news_bundle(self, account_mode="paper", keyword_mode="lexical", force_refresh=False):
        return home_news_bundle(_normalize_account_mode(account_mode), keyword_mode, force_refresh)

    def home_operations(self, account_mode="paper", force_refresh=False, selection=""):
        repo = Repository()
        mode = _normalize_account_mode(account_mode)
        query = (
            "SELECT id FROM paper_accounts ORDER BY updated_at DESC,id DESC LIMIT 1"
            if mode == "paper"
            else "SELECT id FROM live_configs ORDER BY updated_at DESC,id DESC LIMIT 1"
        )
        kind, _, identifier = selection.partition(":")
        account = (
            repo.get_optional("paper_accounts" if kind == "paper" else "strategy_pipeline_accounts", int(identifier))
            if mode == "paper" and kind in {"paper", "portfolio"} and identifier.isdigit()
            else repo.db.query_one(query)
        )
        pending = (
            int(
                repo.db.scalar(
                    "SELECT COUNT(*) FROM paper_orders WHERE account_id=? AND status NOT IN ('已成交','已撤销')",
                    (account["id"],),
                )
                or 0
            )
            if account and mode == "paper" and kind != "portfolio"
            else 0
        )
        key = ["account", mode, selection] if selection else ["account", mode]
        valuation = cached_observation(key) or {}
        rows = action_rows(
            repo, mode, bool(account), valuation.get("exposure") or 0, valuation.get("concentration") or 0, pending
        )
        if account and valuation.get("total_asset") is None:
            rows.insert(
                0,
                {
                    "priority": "高",
                    "category": "账户",
                    "item": "账户估值未提供，风险无法判定",
                    "next_step": "检查账户回传或持仓行情，补齐估值来源",
                },
            )
        return home_operations(rows)
