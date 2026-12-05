"""Build factual report summaries and charts from saved observations."""

from collections import Counter
from math import isfinite
from urllib.parse import urlsplit

import plotly.graph_objects as go

from src.engine.economics.config import economics_config


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _when(row):
    return str(row.get("published_at") or row.get("publish_date") or row.get("date") or "")[:10]


def _link(value):
    try:
        url = urlsplit(str(value or ""))
        if url.scheme in {"http", "https"} and url.hostname and not (url.username or url.password):
            return url.geturl()
    except ValueError:
        pass
    return ""


def _index_chart(data, label):
    chart = go.Figure()
    for series in data["series"]:
        rows = [row for row in series["observations"] if _number(row["close"]) and row["close"] > 0]
        if len(rows) > 1:
            baseline = rows[0]["close"]
            chart.add_scatter(
                x=[row["date"] for row in rows],
                y=[(row["close"] / baseline - 1) * 100 for row in rows],
                name=series["label"],
                mode="lines",
            )
    return chart.update_layout(title=label("区间主要指数表现", "Benchmark returns"), yaxis_ticksuffix="%")


def _macro_charts(data, label):
    unit_groups: dict[tuple[str, str], go.Figure] = {}
    for series in data["series"].values():
        if len(series) < 2:
            continue
        first = series[0]
        unit = first["unit"]
        figure = unit_groups.setdefault((unit, first.get("basis", "")), go.Figure())
        figure.add_scatter(
            x=[row["observation_date"] for row in series],
            y=[row["value"] for row in series],
            name=first["label"],
            mode="lines+markers",
        )
    for (unit, _), figure in unit_groups.items():
        names = "、".join(trace.name for trace in figure.data)
        figure.update_layout(title=label("宏观指标走势", "Macroeconomic trends") + f" · {names}", yaxis_title=unit)
        yield figure


def _financial_charts(data, label):
    definitions = economics_config()["fields"]
    fields = ("revenue", "profit", "operating_cashflow")
    periods = sorted(data["periods"], key=lambda row: row["report_period"])
    for field in fields:
        quarterly = field + "_quarter"
        quarters = [row for row in periods if _number(row.get("metrics", {}).get(quarterly))]
        title = label(definitions[field]["label"], field.replace("_", " ").title())
        if len(quarters) > 1:
            yield go.Figure(
                go.Bar(x=[row["report_period"] for row in quarters], y=[row["metrics"][quarterly] for row in quarters])
            ).update_layout(
                title=f"{title} · {label('单季度', 'Single quarter')}", yaxis_title=definitions[field]["unit"]
            )
            continue
        rows = [row for row in periods if _number(row.get("metrics", {}).get(field))]
        if len(rows) < 2:
            continue
        # The same calendar quarter has the same year-to-date accounting basis.
        for quarter in dict.fromkeys(row["report_period"][5:] for row in rows):
            comparable = [row for row in rows if row["report_period"][5:] == quarter]
            if len(comparable) < 2:
                continue
            figure = go.Figure(
                go.Bar(x=[row["report_period"] for row in comparable], y=[row["metrics"][field] for row in comparable])
            )
            yield figure.update_layout(title=f"{title} · {quarter}", yaxis_title=definitions[field]["unit"])


def additional_charts(kind, data, label):
    if kind == "index_history":
        yield _index_chart(data, label)
    elif kind == "macro" and isinstance(data, dict) and "series" in data:
        yield from _macro_charts(data, label)
    elif kind == "financials" and isinstance(data, dict) and "periods" in data:
        yield from _financial_charts(data, label)
    elif kind == "market_news" and isinstance(data, list):
        counts = Counter(_when(row) for row in data if _when(row))
        if len(counts) > 1:
            dates = sorted(counts)
            yield go.Figure(go.Bar(x=dates, y=[counts[day] for day in dates])).update_layout(
                title=label("收录新闻按日期统计", "Collected articles by date")
            )


def _macro_table(data, label):
    rows = []
    for key in dict.fromkeys([*data["series"], *data.get("prior_period", {})]):
        values = data["series"].get(key, [])
        baseline = data.get("prior_period", {}).get(key)
        if values:
            latest = values[-1]
            previous = values[-2] if len(values) > 1 else baseline
        else:
            latest, previous = baseline, None
        if not latest:
            continue
        change = latest["value"] - previous["value"] if previous and _number(previous["value"]) else None
        rows.append(
            [
                latest["label"],
                latest["observation_date"],
                latest["value"],
                latest["unit"],
                round(change, 4) if change is not None else None,
                previous["observation_date"] if previous else None,
                label("区间内", "In window") if values else label("区间前", "Prior period"),
            ]
        )
    return rows


def observation_tables(evidence, label):
    tables, items = [], []
    for source in evidence["sources"]:
        data, kind = source["data"], source["kind"]
        if kind == "macro" and isinstance(data, dict) and "series" in data:
            headers = [
                label("指标", "Indicator"),
                label("观察期", "Period"),
                label("数值", "Value"),
                label("单位", "Unit"),
                label("变动", "Change"),
                label("比较期", "Comparison period"),
                label("范围", "Scope"),
            ]
            tables.append((label("宏观指标概览", "Macroeconomic observations"), headers, _macro_table(data, label)))
        if kind == "financials" and isinstance(data, dict) and data.get("periods"):
            fields = ("revenue", "profit", "operating_cashflow")
            headers = [
                label("报告期", "Reporting period"),
                label("营业收入", "Revenue"),
                label("归母净利润", "Net profit attributable to shareholders"),
                label("经营现金流", "Operating cash flow"),
            ]
            rows = [
                [row["report_period"], *(row.get("metrics", {}).get(field) for field in fields)]
                for row in sorted(data["periods"], key=lambda row: row["report_period"], reverse=True)
            ]
            tables.append(
                (label("财务数据（累计口径，人民币元）", "Financial results (year to date, CNY)"), headers, rows)
            )
        if kind in {"market_news", "stock_news", "reports"} and isinstance(data, list):
            for row in data:
                if row.get("title"):
                    items.append(
                        {
                            "date": _when(row),
                            "title": row["title"],
                            "publisher": row.get("source") or row.get("org"),
                            "summary": row.get("summary"),
                            "url": _link(row.get("url") or row.get("link")),
                            "id": source["id"],
                        }
                    )
    return tables, sorted(items, key=lambda row: row["date"], reverse=True)
