"""Long-only benchmark-relative optimization with explicit feasibility diagnostics."""

from importlib import import_module

import numpy as np

from src.strategy.composition.contracts import Frame, Observation


def _constituents(frame: Frame, names: list[str], benchmark_id: str) -> tuple[list[dict], list[str]]:
    records: list[dict] = []
    sectors: list[str] = []
    for symbol in names:
        record = frame.metadata.get(symbol, {}).get("benchmark")
        sector = str(frame.metadata.get(symbol, {}).get("sector") or "")
        if not record or record.get("benchmark_id") != benchmark_id:
            raise ValueError("Index enhancement requires the complete dated benchmark universe")
        if not sector:
            raise ValueError("Index enhancement needs dated sector classifications")
        records.append(dict(record))
        sectors.append(sector)
    return records, sectors


def enhance(
    observations: dict[str, Observation], frame: Frame, params: dict, cov: np.ndarray, names: list[str]
) -> tuple[dict, dict]:
    minimize = import_module("scipy.optimize").minimize
    records, sectors = _constituents(frame, names, params["benchmark_id"])
    benchmark = np.asarray([float(row["weight"]) for row in records])
    tolerance = params["solver_tolerance"]
    if abs(float(benchmark.sum()) - 1) > tolerance**0.5:
        raise ValueError("Benchmark weights must sum to one; omitted constituents cannot be silently renormalized")
    if params["exposure"] != 1:
        raise ValueError("Index enhancement uses an explicit fully invested long-only mandate")
    beta = np.asarray([float(row["beta"]) for row in records])
    size = np.asarray([float(row["size_exposure"]) for row in records])
    current = np.asarray([float(frame.account.get("weights", {}).get(s, 0)) for s in names])
    if set(frame.account.get("weights", {})) - set(names):
        raise ValueError("Existing holdings outside the benchmark require an explicit transition plan")
    scores = np.asarray([float(observations[s].value or 0) for s in names])
    alpha = scores - scores.mean()
    maximum = np.asarray([min(params["max_weight"], b + params["max_active_weight"]) for b in benchmark])
    minimum = np.maximum(0, benchmark - params["max_active_weight"])
    turnover_limit = params["index_turnover_limit"] if current.sum() > tolerance else params["initial_turnover_limit"]
    n = len(names)
    sector_vectors = [
        np.asarray([1.0 if sector == group else 0.0 for sector in sectors]) for group in sorted(set(sectors))
    ]
    annual_cov = cov * params["annual_periods"]

    def objective(x):
        active = x[:n] - benchmark
        return float(
            -alpha @ x[:n]
            + params["active_risk_penalty"] * (active @ annual_cov @ active)
            + params["turnover_penalty"] * x[n:].sum()
        )

    def inequalities(x):
        w, movement = x[:n], x[n:]
        active = w - benchmark
        limits = [
            params["tracking_error_limit"] ** 2 - float(active @ annual_cov @ active),
            turnover_limit - float(movement.sum()),
            params["beta_active_limit"] - abs(float(active @ beta)),
            params["size_active_limit"] - abs(float(active @ size)),
        ]
        limits.extend(params["sector_active_limit"] - abs(float(active @ sector)) for sector in sector_vectors)
        return np.concatenate([np.asarray(limits), movement - (w - current), movement + (w - current)])

    initial = np.concatenate([benchmark, np.abs(benchmark - current)])
    bounds = list(zip(minimum, maximum, strict=True)) + [(0, 2)] * n
    if np.any(minimum > maximum) or maximum.sum() < 1 - tolerance:
        raise ValueError("Index weight caps are infeasible for the benchmark")
    solution = minimize(
        objective,
        initial,
        method="SLSQP",
        bounds=bounds,
        constraints=[{"type": "eq", "fun": lambda x: float(x[:n].sum() - 1)}, {"type": "ineq", "fun": inequalities}],
        options={"maxiter": params["solver_iterations"], "ftol": tolerance},
    )
    if (
        not solution.success
        or not np.isfinite(solution.x).all()
        or abs(float(solution.x[:n].sum()) - 1) > tolerance**0.5
        or np.min(inequalities(solution.x)) < -(tolerance**0.5)
    ):
        raise ValueError("Benchmark-relative optimization failed or its constraints are infeasible")
    weights = np.maximum(solution.x[:n], 0)
    active = weights - benchmark
    feasible_tolerance = max(tolerance * 10, np.finfo(float).eps ** 0.5)
    if (
        abs(float(weights.sum()) - 1) > feasible_tolerance
        or float(np.sqrt(max(0, active @ annual_cov @ active))) > params["tracking_error_limit"] + feasible_tolerance
        or abs(float(active @ beta)) > params["beta_active_limit"] + feasible_tolerance
        or abs(float(active @ size)) > params["size_active_limit"] + feasible_tolerance
        or any(
            abs(float(active @ sector)) > params["sector_active_limit"] + feasible_tolerance
            for sector in sector_vectors
        )
        or np.any(np.abs(active) > params["max_active_weight"] + feasible_tolerance)
        or float(np.abs(weights - current).sum()) > turnover_limit + feasible_tolerance
    ):
        raise ValueError("Actual optimizer weights exceed the declared numerical constraint tolerance")
    return dict(zip(names, map(float, weights), strict=True)), {
        "method": "index_enhancement",
        "status": "optimized",
        "benchmark_id": params["benchmark_id"],
        "benchmark_weights": dict(zip(names, map(float, benchmark), strict=True)),
        "cash": float(1 - weights.sum()),
        "tracking_error_ex_ante": float(np.sqrt(max(0, active @ annual_cov @ active))),
        "active_beta": float(active @ beta),
        "active_size": float(active @ size),
        "sector_active": {
            str(group): float(active @ vector)
            for group, vector in zip(sorted(set(sectors)), sector_vectors, strict=True)
        },
        "turnover_l1": float(np.abs(weights - current).sum()),
        "solver_iterations": int(solution.nit),
        "scores_are_expected_returns": False,
        "constraints_scope": "pre_risk_target; risk reductions must be reported separately",
    }
