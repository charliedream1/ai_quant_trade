"""Evidence and selected Skill methods for the standalone research report pages."""

from datetime import date, datetime
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from src.core.config import PROJECT_ROOT
from src.core.exceptions import BusinessError
from src.core.page_analysis_snapshot import portable
from src.core.redaction import redact
from src.data import DataSourceManager
from src.data.market_reference import dated_index_history
from src.engine.economics.config import economics_config
from src.engine.economics.service import EconomicAnalysis

from .config import insight_config
from .evidence import technical_readings


@lru_cache(maxsize=1)
def workspace_config():
    path = PROJECT_ROOT / "egs/config/ui/research_workspace_analysis.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def market_today(market):
    return datetime.now(ZoneInfo(workspace_config()["market_zones"][market])).date()


def guide_preset(task):
    row = workspace_config()["presets"].get(task)
    if row:
        return {
            **row,
            "label": row["label"]["en"],
            "guide_resource": f"page_analysis/research_workspace/{row['guide']}.md",
        }
    return None


def dated_rows(rows, start, end, zone):
    fields = ("published_at", "publish_date", "publish_time", "date", "observation_date", "updated_at")
    selected = []
    for row in rows:
        stamp = next((row[key] for key in fields if row.get(key)), None)
        try:
            when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except ValueError:
            continue
        day = when.astimezone(ZoneInfo(zone)).date() if when.tzinfo else when.date()
        if start <= day <= end:
            selected.append((when.date(), row))
    return [row for _, row in sorted(selected, key=lambda entry: entry[0], reverse=True)]


class WorkspaceEvidence:
    def __init__(self, payload):
        self.market = payload["market"]
        self.symbol = payload["page_inputs"].get("symbol", "")
        self.start = date.fromisoformat(payload["start_date"])
        self.end = date.fromisoformat(payload["end_date"])
        self.zone = payload["market_timezone"]
        self.data = DataSourceManager(market=self.market)
        self.limit = workspace_config()["limits"]["records_per_source"]

    def dated(self, rows):
        return dated_rows(rows, self.start, self.end, self.zone)

    def market_news(self):
        from src.engine.market.news_aggregator import NewsAggregator

        zone = ZoneInfo(self.zone)
        return NewsAggregator(data=self.data).list_news(
            None,
            None,
            None,
            1,
            self.limit,
            start_time=datetime.combine(self.start, datetime.min.time(), zone).isoformat(),
            end_time=datetime.combine(self.end, datetime.max.time(), zone).isoformat(),
        )["items"]

    def macro(self):
        snapshot = EconomicAnalysis().macro(market=self.market)
        series, previous = {}, {}
        latest = self.end.isoformat()
        first = self.start.isoformat()
        for name in economics_config()["macro"]:
            matching = [row for row in snapshot["observations"] if row["series"] == name]
            inside = [row for row in matching if first <= row["observation_date"] <= latest][-self.limit :]
            baseline = next((row for row in reversed(matching) if row["observation_date"] < first), None)
            if inside:
                series[name] = inside
            if baseline:
                previous[name] = baseline
        return (
            {
                "series": series,
                "prior_period": previous,
                "sources": snapshot["sources"],
                "gaps": snapshot["gaps"],
                "interpretation": "In-window observations and separately identified prior-period context. These are current revisions. Original publication dates may be unknown.",
            }
            if series or previous
            else {}
        )

    def index_history(self):
        if self.data.is_mock:
            return {}
        supported = economics_config()["market_history"].get(self.market.lower(), {})
        limits = workspace_config()["limits"]
        series, missing = [], []
        for index, label in list(supported.items())[: limits["index_series"]]:
            try:
                rows = dated_index_history(
                    self.market,
                    index,
                    self.start.isoformat(),
                    self.end.isoformat(),
                    (self.end - self.start).days + 1,
                )
            except (OSError, RuntimeError, ValueError):
                rows = []
            if not rows:
                missing.append(label)
                continue
            samples = min(len(rows), limits["index_chart_samples"])
            positions = [round(i * (len(rows) - 1) / max(1, samples - 1)) for i in range(samples)]
            series.append(
                {
                    "label": label,
                    "observations": [rows[i] for i in positions],
                    "sessions": len(rows),
                    "period_return_pct": round((rows[-1]["close"] / rows[0]["close"] - 1) * 100, 2),
                }
            )
        return {"series": series, "missing_indices": missing} if series else {}

    def financials(self):
        snapshot = EconomicAnalysis().fundamentals(self.symbol, market=self.market)
        rows = [
            row for row in snapshot["periods"] if self.start.isoformat() <= row["report_period"] <= self.end.isoformat()
        ]
        return (
            {
                "periods": rows[-self.limit :],
                "sources": snapshot["sources"],
                "interpretation": "Current published revisions grouped by reporting period.",
            }
            if rows
            else {}
        )

    def price_history(self):
        detail = self.data.stock_detail(self.symbol, kline_count=(self.end - self.start).days + 1, kline_period="daily")
        rows = self.dated(detail.get("kline", []))
        if not rows:
            return {}
        return {
            "indicators": technical_readings(list(reversed(rows)), insight_config()["defaults"]),
            "session_count": len(rows),
            "first_session": rows[-1]["date"],
            "last_session": rows[0]["date"],
            "recent_bars": rows[: self.limit],
            "chart_bars": list(reversed(rows[: workspace_config()["limits"]["index_chart_samples"]])),
        }

    def build(self, name):
        if name in {"indices", "sectors", "company"}:
            if self.end != market_today(self.market):
                return []
            rows = {
                "indices": self.data.indices,
                "sectors": lambda: self.data.sectors(limit=self.limit),
                "company": lambda: [self.data.stock_quote(self.symbol)],
            }[name]()
            return {"snapshot": rows[: self.limit], "scope": "Current observation"} if rows else []
        if name == "reports":
            return self.dated(self.data.reports(symbol=self.symbol or None))[: self.limit]
        if name == "stock_news":
            fetch = getattr(self.data, "stock_news_items", None)
            return self.dated(fetch(self.symbol))[: self.limit] if fetch else []
        return getattr(self, name)()


def collect_workspace(payload, emit):
    collector = WorkspaceEvidence(payload)
    preset = guide_preset(payload["page_task"])
    sources: list[dict[str, Any]] = []
    gaps: list[str] = []
    for name in preset["sources"]:
        emit("tool", f"Loading {name.replace('_', ' ')}")
        try:
            value = collector.build(name)
        except (BusinessError, OSError, RuntimeError, ValueError) as exc:
            gaps.append(f"{name}: source unavailable ({type(exc).__name__})")
            continue
        if value:
            sources.append(
                {
                    "id": f"E{len(sources) + 1}",
                    "kind": name,
                    "data": redact(portable(value)),
                    "data_source": "Tencent Finance" if name == "index_history" else collector.data.source_name,
                    "is_mock": collector.data.is_mock,
                }
            )
        else:
            gaps.append(f"{name}: no usable evidence for the selected dates")
    if not sources:
        raise ValueError("The selected dates have no usable evidence. Try a recent or broader interval.")
    gaps.append(
        "Provider archives may cover only part of the selected interval. Current snapshots are labelled separately."
    )
    return {
        "market": collector.market,
        "data_source": "Public market sources",
        "is_mock": collector.data.is_mock,
        "sources": sources,
        "gaps": gaps,
    }
