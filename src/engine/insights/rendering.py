"""Controlled, self-contained report HTML; model output is always escaped."""

import json
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.subplots import make_subplots

from src.core.workspace_config import workspace_config

from .report_observations import additional_charts, observation_tables


def charts(evidence: dict[str, Any], config: dict[str, Any], language="zh") -> list[str]:
    figures: list[str] = []
    colors = config["defaults"]
    for source in evidence["sources"]:
        kind, rows = source["kind"], source["data"]
        label = lambda zh, en: en if language == "en" else zh  # noqa: E731
        extra = list(additional_charts(kind, rows, label))
        if isinstance(rows, dict):
            rows = (
                rows.get("chart_bars", rows.get("recent_bars", []))
                if kind == "price_history"
                else rows.get("snapshot", [])
            )
        if extra:
            figures.extend(_chart_html(chart, colors, not figures) for chart in extra if chart.data)
            continue
        if kind in {"indices", "sectors"}:
            valid = [row for row in rows if isinstance(row.get("change_pct"), (float, int))]
            if not valid:
                continue
            figure = go.Figure(
                go.Bar(
                    x=[row.get("name") or row.get("code") for row in valid],
                    y=[row["change_pct"] for row in valid],
                    marker_color=[
                        colors["positive_color"] if row["change_pct"] >= 0 else colors["negative_color"]
                        for row in valid
                    ],
                )
            )
            figure.update_layout(title=config["ui"]["chart_" + kind])
        elif kind == "price_history":
            valid = [
                row
                for row in rows
                if all(isinstance(row.get(key), (float, int)) for key in ("open", "high", "low", "close"))
            ]
            if not valid:
                continue
            x = [row["date"] for row in valid]
            figure = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25])
            figure.add_trace(
                go.Candlestick(
                    x=x,
                    open=[r["open"] for r in valid],
                    high=[r["high"] for r in valid],
                    low=[r["low"] for r in valid],
                    close=[r["close"] for r in valid],
                    increasing_line_color=colors["positive_color"],
                    decreasing_line_color=colors["negative_color"],
                ),
                row=1,
                col=1,
            )
            figure.add_trace(go.Bar(x=x, y=[r.get("volume") for r in valid], name="volume"), row=2, col=1)
            figure.update_layout(title=config["ui"]["chart_price"], xaxis_rangeslider_visible=False)
            figure.update_xaxes(tickformat="%Y-%m")
        else:
            continue
        figures.append(_chart_html(figure, colors, not figures))
    return figures


def _chart_html(figure, colors, include_bundle):
    figure.update_layout(
        template="plotly_white",
        height=colors["chart_height"],
        margin={"l": 45, "r": 25, "t": 55, "b": 60},
        colorway=colors["chart_colors"],
        showlegend=len(figure.data) > 1,
        font={"family": "Inter, Microsoft YaHei, Noto Sans CJK SC, sans-serif"},
    )
    return figure.to_html(
        full_html=False, include_plotlyjs=include_bundle, config={"responsive": True, "displaylogo": False}
    )


def render_report(report: dict[str, Any], evidence: dict[str, Any], run: dict[str, Any], config: dict[str, Any]) -> str:
    directory = Path(__file__).with_name("templates")
    environment = Environment(loader=FileSystemLoader(directory), autoescape=select_autoescape(["html"]))
    sources = [
        {**row, "formatted": json.dumps(row["data"], ensure_ascii=False, indent=2)} for row in evidence["sources"]
    ]
    language = "en" if run["request"].get("language") == "en" else "zh"
    tables, dated_evidence = observation_tables(evidence, lambda zh, en: en if language == "en" else zh)
    return environment.get_template("report.html").render(
        report=report,
        evidence=evidence,
        run=run,
        ui=config["ui"],
        sources=sources,
        charts=charts(evidence, config, language),
        tables=tables,
        dated_evidence=dated_evidence,
        risk_notice=workspace_config()["risk_notice"][language],
        css=(directory / "report.css").read_text(encoding="utf-8"),
    )
