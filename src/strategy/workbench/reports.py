"""Read report evidence from a workbench step's saved engine run."""

from src.engine.backtest import BacktestRunner
from src.engine.backtest.saved_runs import load_saved_run
from src.engine.research.qlib_workflow import QlibWorkflowService
from src.strategy.composition.store import PipelineStore


def evidence(key: str, run=None):
    run = run if run is not None else load_saved_run(key)
    engine, _, identifier = key.partition(":")
    report = {"metrics": run.metrics, "scope": run.scope}
    if engine == "backtest":
        runner = BacktestRunner()
        report.update(attribution=runner.attribution(int(identifier)), trades=runner.trades(int(identifier)))
    elif engine == "workshop":
        result = PipelineStore().run(identifier)["result"]
        report["attribution"] = result.get("attribution") or {}
        report["signals"] = result.get("diagnostics") or {}
        if isinstance(result.get("trades"), list):
            report["trades"] = {"items": result["trades"][:20]}
    elif engine == "qlib":
        workflow = QlibWorkflowService()
        row = workflow.detail(int(identifier))
        training = row["params"].get("training_id")
        if training:
            report["training_metrics"] = workflow.detail(training)["training_metrics"]
        metrics = report["metrics"]
        report["portfolio_attribution"] = [
            (label, metrics[key])
            for label, key in (
                ("费前收益", "gross_return"),
                ("费后收益", "net_return"),
                ("基准收益", "benchmark_return"),
                ("费后超额收益", "net_excess_return"),
                ("费用拖累", "fee_drag"),
                ("对账残差", "reconciliation_residual"),
            )
            if key in metrics
        ]
    return report


def improvements(report):
    metrics = report["metrics"]
    suggestions = []
    if any(metrics.get(key) for key in ("total_execution_cost", "commission_paid", "execution_cost_drag", "fee_drag")):
        suggestions.append(
            {
                "evidence": "Recorded transaction costs",
                "test": "Compare a lower turnover configuration with the saved baseline.",
                "measure": "Turnover, total execution cost and net excess return",
            }
        )
    if metrics.get("unfilled_order_count", 0):
        suggestions.append(
            {
                "evidence": "Recorded unfilled orders",
                "test": "Compare a smaller position size under the same participation limit.",
                "measure": "Fill rate, executed exposure and net excess return",
            }
        )
    return suggestions
