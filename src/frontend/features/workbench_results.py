"""Readable result summaries and drilldowns for the selected saved run."""

from html import escape
from math import isfinite
from numbers import Real
from typing import cast

import gradio as gr
from plotly import graph_objects as go
from plotly.subplots import make_subplots

from src.core.redaction import redact
from src.frontend.common.callbacks import safe
from src.frontend.service.backtest_comparison import presentation
from src.strategy.workbench.reports import evidence, improvements
from src.strategy.workbench.service import Workbench

METRICS = (
    ("区间净收益", ("net_return", "total_return"), "pct"),
    ("相对基准收益", ("net_excess_return", "excess_return"), "pct"),
    ("最大回撤", ("max_drawdown",), "pct"),
    ("夏普比率", ("sharpe", "sharpe_ratio"), "ratio"),
    ("年化收益", ("annual_return", "annualized_return"), "pct"),
    ("年化波动", ("annual_volatility", "volatility"), "pct"),
    ("基准收益", ("benchmark_return",), "pct"),
    ("累计换手", ("turnover", "turnover_rate", "turnover_ratio"), "pct"),
    ("费用拖累", ("execution_cost_drag", "fee_drag"), "pct"),
    ("成交数", ("trade_count", "fill_count"), "count"),
    ("未完全成交数", ("unfilled_order_count",), "count"),
    ("胜率", ("win_rate",), "pct"),
    ("执行成本", ("total_execution_cost", "commission_paid"), "money"),
)
CONFIGURATION_LABELS = {
    "market": "市场",
    "engine": "运行引擎",
    "source": "数据源",
    "start_date": "评估开始日",
    "end_date": "评估结束日",
    "symbols": "标的代码",
    "pool_snapshot": "股票池",
    "snapshot_id": "研究快照",
    "strategy_id": "策略",
    "version_id": "图形策略版本",
    "dataset": "数据集",
    "native_pool": "原生股票池",
    "signal": "模型或信号",
    "portfolio": "组合策略",
    "periods": "训练、验证与测试区间",
    "initial_capital": "初始资金",
    "benchmark": "运行基准",
    "cost_profile": "费用方案",
    "open_bps": "买入费率（基点）",
    "close_bps": "卖出费率（基点）",
    "slippage_bps": "滑点（基点）",
}


def _configuration_value(field, value):
    if value is None or value == "":
        return "引擎默认" if field in {"open_bps", "close_bps", "slippage_bps", "cost_profile"} else "—"
    if isinstance(value, list):
        return "、".join(map(str, value)) or "—"
    if isinstance(value, dict):
        selection = value.get("symbols") or []
        return f"{len(selection)} 只 · {str(value.get('sha256') or '')[:8]}"
    return str(redact(value))


def comparison_view(report):
    rows = [
        [
            label,
            CONFIGURATION_LABELS.get(field, field),
            _configuration_value(field, before),
            _configuration_value(field, after),
        ]
        for label, field, before, after in report["configuration_changes"]
    ]
    message = "" if rows else "选定的回测使用相同的实验配置。"
    return gr.update(visible=True), *presentation(report, compact=True), message, rows


def _number(number, kind):
    if not isinstance(number, Real) or not isfinite(number):
        return None
    if kind == "pct":
        return f"{round(cast(float, number) * 100, 2) + 0.0:.2f}%"
    if kind == "count":
        return f"{number:,.0f}"
    return f"{number:,.2f}"


def _metric_rows(metrics):
    rows = []
    for label, keys, kind in METRICS:
        for key in keys:
            value = _number(metrics.get(key), kind)
            if value is not None:
                rows.append([label, value])
                break
    return rows


def _cards(rows):
    return (
        '<div class="workbench-metrics">'
        + "".join(
            f"<div><small>{escape(label)}</small><strong>{escape(value)}</strong></div>" for label, value in rows[:4]
        )
        + "</div>"
    )


def _performance(run):
    days, equity = run.curve["dates"], run.curve["equity"]
    if not days or len(days) != len(equity) or equity[0] <= 0:
        return go.Figure()
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.08)
    first = equity[0]
    figure.add_trace(go.Scatter(x=days, y=[point / first for point in equity], name="策略净值"), row=1, col=1)
    baseline = run.curve.get("benchmark", [])
    if len(baseline) == len(days) and baseline[0]:
        figure.add_trace(
            go.Scatter(x=days, y=[point / baseline[0] for point in baseline], name=run.benchmark_label or "基准"),
            row=1,
            col=1,
        )
    peak = first
    drawdown = []
    for value in equity:
        peak = max(peak, value)
        drawdown.append(value / peak - 1)
    figure.add_trace(go.Scatter(x=days, y=drawdown, name="回撤", fill="tozeroy"), row=2, col=1)
    figure.update_yaxes(title_text="归一化净值", row=1, col=1)
    figure.update_yaxes(title_text="回撤", tickformat=".2~%", row=2, col=1)
    figure.update_layout(
        height=405,
        hovermode="x unified",
        margin={"l": 48, "r": 16, "t": 38, "b": 30},
        legend={"orientation": "h", "x": 0, "y": 1.14},
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return figure


def _contributions(details):
    attribution = details.get("attribution") or {}
    if securities := attribution.get("security_pnl"):
        return "标的贡献（含已记录的持仓收益与交易成本）", [
            [symbol, _number(value, "money")] for symbol, value in securities.items()
        ]
    if closed := attribution.get("by_symbol"):
        return "标的贡献（按已平仓交易统计）", [[row["name"], _number(row["pnl"], "money")] for row in closed]
    if portfolio := details.get("portfolio_attribution"):
        return "组合归因（比例）", [[label, _number(value, "pct")] for label, value in portfolio]
    return "当前结果没有可展示的归因明细。", []


def _signals(details):
    rows = []
    labels = {"ic": "IC", "icir": "ICIR", "rank ic": "Rank IC", "rank icir": "Rank ICIR"}
    for name, value in details.get("training_metrics", {}).items():
        if label := labels.get(name.lower().replace("_", " ")):
            if display := _number(value, "ratio"):
                rows.append([label, display, "Qlib 训练产物"])
    for node, record in details.get("signals", {}).get("factor_diagnostics", {}).items():
        for key, metric in record.get("research", {}).get("metrics", {}).items():
            value = metric.get("rank_ic_mean")
            if isinstance(value, Real) and isfinite(value):
                rows.append([f"{node} · {key}", f"{value:.4f}", "平均 Rank IC"])
    return rows


def _trades(details):
    trades = details.get("trades") or {}
    return [
        [row.get("symbol", ""), row.get("entry_date", ""), row.get("exit_date", ""), _number(row.get("pnl"), "money")]
        for row in trades.get("items", [])
    ]


def _report(current, step):
    if not current or not step:
        raise ValueError("请选择已完成的回测")
    service = Workbench()
    key = service.result_key(current[0], step)
    run = service.result(current[0], step)
    details = evidence(key, run)
    rows = _metric_rows(details["metrics"])
    attribution_note, contributions = _contributions(details)
    signals = _signals(details)
    trades = _trades(details)
    suggestions = [[row["evidence"], row["test"], row["measure"]] for row in improvements(details)]
    scope = {**details["scope"], "benchmark": run.benchmark_label, "engine": run.engine}
    return (
        gr.update(visible=True),
        f"**{run.label}** · {run.curve['dates'][0]} 至 {run.curve['dates'][-1]}",
        _cards(rows),
        _performance(run),
        rows,
        signals,
        "暂无该策略可用的因子或训练指标。" if not signals else "",
        trades,
        attribution_note,
        contributions,
        suggestions,
        redact(scope),
    )


def render_result_panel(open_result, session, result):
    with gr.Group(visible=False) as panel:
        title = gr.Markdown(elem_classes=["workbench-report-title"])
        cards = gr.HTML()
        curve = gr.Plot(show_label=False)
        with gr.Accordion("完整绩效指标", open=False):
            metrics = gr.Dataframe(headers=["指标", "结果"], interactive=False)
        with gr.Accordion("因子与信号", open=False):
            signals_empty = gr.Markdown()
            signals = gr.Dataframe(headers=["因子或指标", "结果", "口径"], interactive=False)
        with gr.Accordion("成交明细", open=False):
            trades = gr.Dataframe(headers=["标的", "开仓日", "平仓日", "盈亏"], interactive=False)
        with gr.Accordion("归因与优化建议", open=False):
            attribution_note = gr.Markdown()
            attribution = gr.Dataframe(headers=["标的或归因项", "贡献"], interactive=False)
            suggestions = gr.Dataframe(headers=["依据", "建议验证", "对比指标"], interactive=False)
        with gr.Accordion("运行参数与数据追溯", open=False):
            scope = gr.JSON(show_label=False)
    outputs = [
        panel,
        title,
        cards,
        curve,
        metrics,
        signals,
        signals_empty,
        trades,
        attribution_note,
        attribution,
        suggestions,
        scope,
    ]
    open_result.click(safe(_report, cancel_outputs=len(outputs)), [session, result], outputs)
    result.change(lambda: gr.update(visible=False), outputs=panel, queue=False)
    session.change(lambda: gr.update(visible=False), outputs=panel, queue=False)
