"""Presentation of saved net-equity curves and comparison metrics."""

import pandas as pd
import plotly.graph_objects as go
from plotly.colors import qualitative
from plotly.subplots import make_subplots

METRIC_COLUMNS = (
    ("return", "区间收益"),
    ("annual_return", "年化收益"),
    ("drawdown", "最大回撤"),
    ("volatility", "年化波动"),
    ("sharpe", "夏普（无风险利率为零）"),
    ("benchmark_return", "基准收益"),
    ("excess_return", "超额收益"),
    ("tracking_error", "年化跟踪误差"),
    ("information_ratio", "信息比率"),
)


def presentation(result, *, compact=False):
    dates, runs = result["dates"], result["runs"]
    plot = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.08)
    if result["benchmark"]:
        _benchmark_trace(plot, dates, result["benchmark"], result["benchmark_label"])
    metrics, scopes = [], []
    displayed_benchmarks = set()
    for index, row in enumerate(runs):
        name = row.get("workbench_label") or f"{row['label']} · {row['version']}"
        color = qualitative.Plotly[index]
        plot.add_trace(go.Scatter(x=dates, y=row["equity"], name=name, line={"color": color}), row=1, col=1)
        plot.add_trace(
            go.Scatter(x=dates, y=row["drawdown"], name=name, line={"color": color}, showlegend=False), row=2, col=1
        )
        if row["saved_benchmark"]:
            signature = (row["benchmark_label"], tuple(row["saved_benchmark"]))
            if not compact or signature not in displayed_benchmarks:
                label = row["benchmark_label"] if compact else f"{row['label']} · {row['benchmark_label']}"
                _benchmark_trace(plot, dates, row["saved_benchmark"], label, "#666666" if compact else color)
                displayed_benchmarks.add(signature)
        metrics.append(
            {
                "回测记录": name,
                **{
                    title: _format_metric(row["metrics"].get(key), key not in {"sharpe", "information_ratio"})
                    for key, title in METRIC_COLUMNS
                },
            }
        )
        scope, saved = row["scope"], row["full_run"]
        selection = scope.get("pool_snapshot") or {}
        preset = selection.get("research_preset") or {}
        universe = scope.get("symbols") or scope.get("universe") or "—"
        scopes.append(
            {
                "回测记录": name,
                "引擎": row["engine"],
                "原始区间": f"{scope.get('start_date', '—')} ~ {scope.get('end_date', '—')}",
                "标的或股票池": ", ".join(universe) if isinstance(universe, list) else universe,
                "研究预设": preset.get("label", "—"),
                "研究参考基准": preset.get("benchmark", "—"),
                "论文报告指标": _paper_reference(preset),
                "股票池清单摘要": selection.get("preset_manifest_sha256", "—"),
                "基准": row["benchmark_label"] or "—",
                "全期成交数": saved["trades"],
                "全期换手": _format_metric(saved["turnover"]),
                "全期胜率": _format_metric(saved["win_rate"]),
                "全期盈亏比": _format_metric(saved["profit_factor"], False),
                "全期执行成本": saved["fees"],
                "全期费用拖累": _format_metric(saved["fee_drag"]),
                "全期未完全成交": saved["unfilled"],
            }
        )
    plot.update_yaxes(title_text="净值", row=1, col=1)
    plot.update_yaxes(title_text="回撤", tickformat=".2~%", row=2, col=1)
    plot.update_layout(height=535, hovermode="x unified", template="plotly_white")
    if compact:
        plot.update_layout(height=435, margin={"l": 53, "r": 16, "t": 36, "b": 26}, legend={"orientation": "h"})
    status = f"共同区间 {dates[0]} 至 {dates[-1]} · {len(dates)} 个净值观察日 · 首日净值为 1"
    if result["warning"]:
        status += f"\n\n{result['warning']}"
    return status, pd.DataFrame(metrics), plot, pd.DataFrame(scopes)


def _benchmark_trace(plot, dates, values, label, color="#666666"):
    plot.add_trace(go.Scatter(x=dates, y=values, name=label, line={"dash": "dot", "color": color}), row=1, col=1)


def _format_metric(value, percentage=True):
    if value is None:
        return "—"
    return f"{value:.2%}" if percentage else f"{value:.3f}"


def _paper_reference(preset):
    if preset.get("kind") != "paper":
        return "—"
    reference = preset.get("reference", {})
    values = ", ".join(
        f"{key}: {_format_metric(value, key == 'annual_excess_return')}" for key, value in reference.items()
    )
    return f"部分复现 · {values}" if values else "部分复现"
