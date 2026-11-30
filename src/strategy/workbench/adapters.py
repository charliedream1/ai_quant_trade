"""Link saved workbench inputs to the existing research engines."""

from src.core.research_periods import research_periods
from src.core.task_control import cancel_lease, lease_alive
from src.data import DataSourceManager
from src.engine.backtest import BacktestRunner, jobs
from src.engine.composition.data import load_snapshot
from src.engine.research import qlib_lab
from src.engine.research.qlib_workflow import QLIB_TASK, QlibWorkflowService
from src.strategy.composition.service import PipelineService
from src.strategy.composition.validation import digest
from src.strategy.parameters import StrategyParameters

from .configuration import Configuration, identity


def strategy_identity(config: Configuration) -> dict[str, str]:
    if config.engine == "event":
        assert config.strategy_id is not None
        resolved = StrategyParameters().resolve(config.strategy_id)
        return {"signal": identity([resolved["source"], resolved["resolved_params"]])}
    if config.engine == "composition":
        assert config.version_id is not None
        return {"signal": digest(PipelineService().store.version(config.version_id, verify=True)["compiled"])}
    settings = qlib_lab.lab_settings()
    return {
        "signal": identity(settings["models"].get(config.signal) or settings["signal_profiles"].get(config.signal)),
        "portfolio": identity(settings["strategies"].get(config.portfolio)),
    }


def needs_training(config: Configuration) -> bool:
    if config.engine != "qlib":
        return False
    settings = qlib_lab.lab_settings()
    if config.signal in settings["models"]:
        return True
    kind = settings["signal_profiles"].get(config.signal, {}).get("kind")
    if kind not in {"rule", "reinforcement"}:
        raise ValueError("Unknown Qlib signal profile.")
    return kind == "reinforcement"


def qlib_coverage(config: Configuration):
    periods = research_periods(config.periods) if config.periods else {"test": config.data_window()}
    profile, calendar, scope = qlib_lab._checked_scope(config.dataset, config.native_pool, periods)
    if scope["region"].upper() != config.market:
        raise ValueError("The dataset belongs to another market.")
    directory = qlib_lab._dataset(profile)
    inventory = []
    for path in sorted((directory / "features").glob("*/*.day.bin")):
        stat = path.stat()
        inventory.append((path.relative_to(directory).as_posix(), stat.st_size, stat.st_mtime_ns))
    return {**scope, "coverage": [calendar[0], calendar[-1]], "feature_inventory": identity(inventory)}


def prepare(config: Configuration, emit, checkpoint):
    if config.engine == "qlib":
        return qlib_coverage(config)
    first, last = config.data_window()
    request = {
        "market": config.market,
        "symbols": config.symbols,
        "start_date": first,
        "end_date": last,
        "_checkpoint": checkpoint,
    }
    if config.source == "snapshot":
        request["snapshot_id"] = config.snapshot_id
    if config.source == "historical_preset":
        request["pool_snapshot"] = config.pool_snapshot
    snapshot = load_snapshot(request, {"universe": {}}, emit, DataSourceManager(mode="real", market=config.market))
    if snapshot["market"] != config.market or snapshot.get("is_mock"):
        raise ValueError("Data preparation requires real observations for the selected market.")
    coverage = {}
    for symbol in config.symbols:
        rows = [row["date"] for row in snapshot["history"].get(symbol, []) if first <= row["date"] <= last]
        if not rows:
            raise ValueError(f"No observations for {symbol} in the requested window.")
        coverage[symbol] = [rows[0], rows[-1], len(rows)]
    return {
        "snapshot_id": digest(snapshot),
        "coverage": coverage,
        "observations": sum(row[2] for row in coverage.values()),
    }


def launch_training(config: Configuration, data):
    verify_qlib_data(config, data)
    if not config.periods:
        raise ValueError("Training requires train, validation and test dates.")
    run = qlib_lab.launch_training(
        config.dataset, config.signal, config.periods, config.native_pool, config.pool_snapshot
    )
    return {"engine": "qlib", "run_id": run["id"]}


def verify_qlib_data(config, data):
    if qlib_coverage(config) != data:
        raise ValueError("The registered Qlib data scope changed. Check data again.")


def launch_backtest(config: Configuration, data, model):
    first, last = config.start_date.isoformat(), config.end_date.isoformat()
    if config.engine == "qlib":
        verify_qlib_data(config, data)
        options = {"capital": config.initial_capital}
        if config.slippage_bps is not None:
            options["slippage_bps"] = config.slippage_bps
        fees = (config.open_bps, config.close_bps)
        if model:
            run = qlib_lab.launch_backtest(
                model["run_id"], config.portfolio, first, last, config.benchmark, *fees, **options
            )
        else:
            run = qlib_lab.launch_rule_backtest(
                config.dataset,
                config.native_pool,
                config.signal,
                config.portfolio,
                first,
                last,
                config.benchmark,
                *fees,
                pool_snapshot=config.pool_snapshot,
                **options,
            )
        return {"engine": "qlib", "run_id": run["id"]}
    costs = {
        key: value
        for key, value in (
            ("profile", config.cost_profile or None),
            ("buy_commission_rate", config.open_bps / 10000 if config.open_bps is not None else None),
            ("sell_commission_rate", config.close_bps / 10000 if config.close_bps is not None else None),
            ("slippage_rate", config.slippage_bps / 10000 if config.slippage_bps is not None else None),
            ("slippage_mode", "ratio" if config.slippage_bps is not None else None),
        )
        if value is not None
    }
    payload = {
        "market": config.market,
        "symbols": config.symbols,
        "pool_snapshot": config.pool_snapshot,
        "start_date": first,
        "end_date": last,
        "initial_capital": config.initial_capital,
    }
    if costs:
        payload["execution_costs"] = costs
    if config.engine == "composition":
        run = PipelineService().start(
            {
                **payload,
                "version_id": config.version_id,
                "mode": "backtest",
                "agent_mode": "off",
                "initial_cash": config.initial_capital,
                "snapshot_id": data["snapshot_id"],
            }
        )
        return {"engine": "workshop", "run_id": run["id"]}
    run = jobs.submit(
        {
            **payload,
            "strategy_id": config.strategy_id,
            "engine": "simple",
            "price_adjustment": "none",
            "_workbench_snapshot": data["snapshot_id"],
        }
    )
    return {"engine": "backtest", "run_id": run["id"]}


def run_status(artifact):
    engine, run_id = artifact["engine"], artifact["run_id"]
    if engine == "qlib":
        run = QlibWorkflowService().detail(run_id)
    elif engine == "workshop":
        run = PipelineService().detail(run_id)
    else:
        run = BacktestRunner().detail(run_id)
        if run["status"] in {"queued", "running"} and not lease_alive("backtest", run_id):
            return "interrupted", run.get("progress")
    return run["status"], run.get("progress")


def cancel_run(artifact):
    engine, run_id = artifact["engine"], artifact["run_id"]
    if engine == "workshop":
        return PipelineService().cancel(run_id)
    if engine == "qlib":
        return cancel_lease(QLIB_TASK, run_id)
    return jobs.cancel(run_id)
