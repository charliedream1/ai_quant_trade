"""Validate the persisted workbench inputs and derive dependency identities."""

import hashlib
import json
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.core.research_periods import research_periods
from src.engine.backtest.pools import normalize_pool_symbols, verified_pool


def identity(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    market: Literal["CN", "US", "HK"]
    engine: Literal["event", "composition", "qlib"]
    source: Literal["market", "historical_preset", "snapshot", "qlib"]
    start_date: date
    end_date: date
    symbols: list[str] = Field(default_factory=list)
    pool_snapshot: dict[str, Any] | None = None
    snapshot_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    strategy_id: int | None = Field(default=None, gt=0)
    version_id: int | None = Field(default=None, gt=0)
    dataset: str = ""
    native_pool: str = ""
    signal: str = ""
    portfolio: str = ""
    periods: list[str] = Field(default_factory=list)
    initial_capital: float = Field(gt=0)
    benchmark: str = ""
    cost_profile: str = ""
    open_bps: float | None = Field(default=None, ge=0)
    close_bps: float | None = Field(default=None, ge=0)
    slippage_bps: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_scope(self):
        if not self.start_date <= self.end_date <= date.today():
            raise ValueError("Select an ordered historical evaluation window.")
        if (self.engine == "qlib") != (self.source == "qlib"):
            raise ValueError("Qlib runs require a registered Qlib dataset.")
        if self.engine == "qlib":
            if not self.dataset or not self.signal or not self.portfolio or self.market == "HK":
                raise ValueError("Select a Qlib dataset, signal, portfolio and a supported market.")
            if self.periods:
                test_start, test_end = research_periods(self.periods)["test"]
                if not test_start <= self.start_date.isoformat() <= self.end_date.isoformat() <= test_end:
                    raise ValueError("The evaluation window must be within the declared test period.")
        elif self.engine == "event" and self.strategy_id is None:
            raise ValueError("Select a saved strategy.")
        elif self.engine == "composition" and self.version_id is None:
            raise ValueError("Select a published graphical strategy version.")
        if self.source == "snapshot" and not self.snapshot_id:
            raise ValueError("Select an imported research snapshot.")
        if self.source == "historical_preset" and not (self.pool_snapshot or {}).get("research_preset"):
            raise ValueError("Apply a historical stock-pool preset.")
        if self.pool_snapshot:
            first = self.periods[0] if self.periods else self.start_date.isoformat()
            verified_pool(
                self.pool_snapshot, self.market, first, self.end_date.isoformat() if not self.periods else None
            )
        if self.engine != "qlib":
            self.symbols = normalize_pool_symbols(
                (self.pool_snapshot or {}).get("symbols") or self.symbols, self.market
            )
            if not self.symbols:
                raise ValueError("Apply a stock pool or enter at least one symbol.")
        return self

    def data_window(self) -> tuple[str, str]:
        if self.periods:
            periods = research_periods(self.periods)
            return periods["train"][0], periods["test"][1]
        return self.start_date.isoformat(), self.end_date.isoformat()

    def data_key(self) -> str:
        return identity(
            [
                self.market,
                self.source,
                self.data_window(),
                self.symbols,
                self.pool_snapshot,
                self.snapshot_id,
                self.dataset,
                self.native_pool,
            ]
        )
