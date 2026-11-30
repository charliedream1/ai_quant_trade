"""Render the retained real-data acceptance matrix as portable HTML and CSV."""

import csv
import html
import json
from pathlib import Path

import plotly.graph_objects as go


def result_table(rows: list) -> str:
    headings = ["Recipe", "Status", "Net return", "Max drawdown", "Reference return", "Fills", "Execution cost (CNY)"]
    body = []
    for row in rows:
        blocked = row["status"] != "completed"
        cells = [
            row["strategy"],
            "BLOCKED: 2024-06-03" if blocked else "Completed",
            "Unavailable" if blocked else f"{row['total_return']:.2%}",
            "Unavailable" if blocked else f"{row['max_drawdown']:.2%}",
            "Partial only" if blocked else f"{row['benchmark_return']:.2%}",
            str(row["trade_count"]),
            f"{row['total_execution_cost']:,.2f}" + (" (partial)" if blocked else ""),
        ]
        body.append("<tr>" + "".join("<td>" + html.escape(cell) + "</td>" for cell in cells) + "</tr>")
    return (
        "<table><thead><tr>"
        + "".join("<th>" + h + "</th>" for h in headings)
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


def build(cfg: dict) -> None:
    output = Path(cfg["output"])
    rows = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    defaults = [row for row in rows if row["strategy"] in cfg["cases"]]
    diagnostics = [row for row in rows if row not in defaults]
    figures = []
    for group, selected in [
        ("ETF recipes", defaults[:2] + defaults[3:5]),
        ("Stock sample recipes", [defaults[2], *defaults[5:]]),
        ("Diagnostic variants", diagnostics),
    ]:
        figure = go.Figure()
        references = set()
        for row in selected:
            result = json.loads((output / (row["strategy"] + "-run.json")).read_text(encoding="utf-8"))["result"]
            curve = result["curve"]
            figure.add_trace(
                go.Scatter(
                    x=curve["dates"],
                    y=[v / cfg["capital"] for v in curve["equity"]],
                    name=row["strategy"],
                    line={"dash": "dash" if row["status"] != "completed" else "solid"},
                )
            )
            key = tuple(curve["benchmark"])
            if key not in references and row["status"] == "completed":
                references.add(key)
                figure.add_trace(
                    go.Scatter(
                        x=curve["dates"],
                        y=[v / cfg["capital"] for v in curve["benchmark"]],
                        name=row["strategy"] + " reference",
                        line={"dash": "dot", "width": 1},
                    )
                )
        figure.update_layout(
            title=group,
            template="plotly_white",
            height=510,
            yaxis_title="NAV / starting capital",
            legend={"orientation": "h", "y": -0.2},
            margin={"l": 55, "r": 30, "t": 55, "b": 140},
        )
        figures.append(
            figure.to_html(
                full_html=False, include_plotlyjs=not figures, config={"displaylogo": False, "responsive": True}
            )
        )
    checks = sum(row["checked_fills"] for row in rows)
    signals = sum(row["checked_signals"] for row in rows)
    max_error = max(row["max_nav_error"] for row in rows)
    sections = f"""<h1>Real strategy backtest validation</h1>
<p>Actual archived market data · {cfg["start_date"]} to {cfg["end_date"]} · CNY {cfg["capital"]:,.0f} starting capital · fixed recipes</p>
<p><strong>Eight of nine default recipes complete the interval. Default index enhancement is blocked by an infeasible reentry mandate. These results do not establish production readiness or durable alpha.</strong></p>
<h2>Default recipes</h2>{result_table(defaults)}
<h2>Separately labeled diagnostics</h2>{result_table(diagnostics)}
<p>ERC and minimum variance are registered risk-allocation alternatives. The index diagnostic alone raises index_turnover_limit from 0.3 to 1.0 following discovery of infeasibility. It still records post-risk benchmark deviations and loses money in this sample. It does not clear the default configuration.</p>
<h2>Independent verification</h2>
<p>{checks} fills and {signals} signal observations checked. Maximum daily portfolio NAV discrepancy: {max_error:.10f} CNY. Cash, fees, next-open timing, gross ex-date reinvestment references and drawdown arithmetic were independently replayed. Browser import/execution and an independent CLI run reproduce the API financial-quality equity and cash curves exactly.</p>
<h2>Inputs and assumptions</h2>
<p>Raw Tencent daily bars: 322 aligned sessions per instrument, with warmup from {cfg["history_start"]}; actual Shanghai index dates validate the session set. ETF pools: {", ".join(cfg["etf_symbols"])}; sector/theme ETFs: {", ".join(cfg["sector_etfs"])}; fixed stock sample: {", ".join(cfg["stock_symbols"])}. Financial inputs are frozen FY2023 annual-only observations from original issuer PDFs, not a complete quarterly PIT database. Valuation uses the previous completed close and original annual share counts. Ratios reported in ten-thousand CNY are explicitly converted.</p>
<p>Commission 0.03% per side, adverse 0.05% slippage rounded to tick, conservative T+1 and 100-unit lots. Stock orders additionally use a CNY5 commission minimum, 0.05% sell stamp tax and 0.001% transfer fees. ETF orders have no stock stamp tax. Uninvested cash earns zero. Distributions are gross: investor-specific dividend withholding is outside this acceptance.</p>
<p>Imported historical suspension/limit flags and certified security-master histories are unavailable; research mode lists that gap. Day bars cannot prove intraday queue execution. Sector labels are a fixed declared taxonomy. The stock reference is a custom three-stock fixed-start total-return ledger, not an official CSI return. Reference holdings are fractional, start at the first close, reinvest on ex-date and have no costs; actual holdings obey payment-date cash availability.</p>
<h2>Corrections and unresolved finding</h2>
<p>Original notices override incomplete third-party corporate actions: CATL ordinary plus special dividend, Moutai special distribution, and the exchange ex-date of Yinhua Rili (registration December 30, 2024; exchange ex-date December 31; payment January 6, 2025). Its 2023 warmup event has the same registration/ex-date distinction. Raw earlier attempts remain archived.</p>
<p>The ledger now recognizes receivables until payment, and valid dividend sustainability exclusions no longer become missing-evidence failures. New dated benchmark revisions retarget even at unchanged weights. Default index enhancement stops on June 3 after risk exits leave about 73% cash while the next rebalance permits only 30% L1 turnover and requires full investment. No full-period result is assigned to that default run.</p>
<p>The isolated application screenshot includes a global calendar initialization warning; the explicit imported historical dates were independently checked against the actual Shanghai index calendar. No global-calendar completeness or live-trading readiness is claimed.</p>
<h2>Original sources</h2><ul>"""
    for symbol, record in cfg["filings"].items():
        sections += (
            '<li><a href="'
            + html.escape(record["url"], quote=True)
            + '">'
            + symbol
            + " FY2023 original annual report</a></li>"
        )
    sections += "</ul>" + "".join(figures)
    style = "body{font:16px/1.65 system-ui,sans-serif;max-width:1400px;margin:36px auto;padding:0 24px;color:#172a3a;background:#f8fafc}h1,h2{color:#12516c}table{border-collapse:collapse;width:100%;background:white;font-size:14px}th,td{padding:10px;border:1px solid #d8e2ea;text-align:left}th{background:#e4f0f5}td:first-child{overflow-wrap:anywhere}a{color:#1765a1}"
    (output / "report.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Real strategy backtest validation</title><style>'
        + style
        + "</style><body>"
        + sections
        + "</body></html>",
        encoding="utf-8",
    )
    fields = [
        "strategy",
        "status",
        "performance_scope",
        "sessions",
        "partial_return_until_rejection",
        "total_return",
        "max_drawdown",
        "benchmark_return",
        "trade_count",
        "total_execution_cost",
        "max_nav_error",
        "max_cash_error",
        "checked_signals",
        "seconds",
    ]
    with (output / "results.csv").open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            exported = dict(row)
            if row["status"] != "completed":
                exported["partial_return_until_rejection"] = exported["total_return"]
                for key in ("total_return", "max_drawdown", "benchmark_return"):
                    exported[key] = None
            writer.writerow(exported)
