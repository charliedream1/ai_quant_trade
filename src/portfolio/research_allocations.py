"""Long-only research allocations over dated returns and current holdings."""

from importlib import import_module
from typing import Any

import numpy as np

from src.strategy.composition.config import fail

NUMERICAL_METHODS = frozenset(
    {"mean_variance", "maximum_diversification", "black_litterman", "min_cvar", "multi_period", "robust_cvar"}
)


def black_litterman(names, matrix, frame, params):
    benchmark = params["equilibrium_weights"]
    if not benchmark:
        return_weights = {name: frame.metadata.get(name, {}).get("benchmark", {}).get("weight", 0) for name in names}
        benchmark = return_weights
    prior_weights = np.asarray([benchmark.get(name, 0.0) for name in names])
    if prior_weights.sum() <= 0:
        raise fail("invalid", "Black–Litterman requires equilibrium weights")
    prior = params["risk_aversion"] * matrix @ (prior_weights / prior_weights.sum())
    views = [
        view
        for view in params["return_views"]
        if view["available_date"] < frame.as_of and set(view["weights"]) <= set(names)
    ]
    if not views:
        return prior, {"prior": prior.tolist(), "posterior": prior.tolist(), "views_used": 0}
    design = np.asarray([[view["weights"].get(name, 0.0) for name in names] for view in views])
    variance = params["view_tau"] * matrix
    projected = design @ variance @ design.T
    confidence = np.asarray([view["confidence"] for view in views])
    noise = np.diag(np.diag(projected) * (1 - confidence) / confidence)
    returns = np.asarray([view["daily_return"] for view in views])
    posterior = prior + variance @ design.T @ np.linalg.solve(projected + noise, returns - design @ prior)
    return posterior, {"prior": prior.tolist(), "posterior": posterior.tolist(), "views_used": len(views)}


def _tail_allocation(returns, previous, params, turnover, radius):
    linprog = import_module("scipy.optimize").linprog
    count, assets = returns.shape
    # Variables are weights, turnover, the loss quantile, scenario excess losses, and maximum weight.
    size = 2 * assets + count + 2
    weights, changes = slice(0, assets), slice(assets, 2 * assets)
    quantile, excess, concentration = 2 * assets, slice(2 * assets + 1, size - 1), size - 1
    objective = np.zeros(size)
    objective[changes] = params["turnover_penalty"]
    objective[quantile] = 1
    objective[excess] = 1 / (count * (1 - params["tail_probability"]))
    objective[concentration] = radius
    constraints = np.zeros((count + 3 * assets + 1, size))
    rhs = np.zeros(len(constraints))
    constraints[:count, weights] = -returns
    constraints[:count, quantile] = -1
    constraints[:count, excess] = -np.eye(count)
    identity = np.eye(assets)
    for index, direction in enumerate((1, -1)):
        rows = slice(count + index * assets, count + (index + 1) * assets)
        constraints[rows, weights] = direction * identity
        constraints[rows, changes] = -identity
        rhs[rows] = direction * previous
    constraints[count + 2 * assets : -1, weights] = identity
    constraints[count + 2 * assets : -1, concentration] = -1
    constraints[-1, changes], rhs[-1] = 1, turnover
    if params["cvar_return_floor"]:
        floor_constraint = np.zeros(size)
        floor_constraint[weights] = -returns.mean(axis=0)
        constraints = np.vstack((constraints, floor_constraint))
        rhs = np.r_[rhs, -params["cvar_return_floor"][0]]
    total = np.zeros((1, size))
    total[0, weights] = 1
    result = linprog(
        objective,
        A_ub=constraints,
        b_ub=rhs,
        A_eq=total,
        b_eq=[params["exposure"]],
        bounds=[(0, params["max_weight"])] * assets + [(0, None)] * assets + [(None, None)] + [(0, None)] * (count + 1),
        method="highs",
    )
    if not result.success:
        raise fail("solver_failed", result.message)
    return result.x[weights], {
        "scenario_count": count,
        "tail_scenarios": count * (1 - params["tail_probability"]),
        "loss_quantile": float(result.x[quantile]),
        "ambiguity_radius": radius,
        "objective": float(result.fun),
    }


def _smooth_allocation(method, estimates, matrix, previous, params, turnover):
    minimize = import_module("scipy.optimize").minimize
    count = len(previous)
    periods = params["optimization_periods"] if method == "multi_period" else 1
    volatility = np.sqrt(np.diag(matrix))

    def movements(weights):
        return np.abs(np.diff(np.vstack((previous, weights.reshape(periods, count))), axis=0))

    def objective(vector):
        weights = vector.reshape(periods, count)
        variances = np.einsum("ti,ij,tj->t", weights, matrix, weights)
        if method == "maximum_diversification":
            return -float(weights[0] @ volatility / np.sqrt(max(float(variances[0]), 1e-12)))
        utility = weights @ estimates - params["risk_aversion"] * variances / 2
        return float(-utility.sum() + params["turnover_penalty"] * movements(vector).sum())

    result = minimize(
        objective,
        np.full(periods * count, params["exposure"] / count),
        method="SLSQP",
        bounds=[(0, params["max_weight"])] * (periods * count),
        constraints=[
            {"type": "eq", "fun": lambda w: w.reshape(periods, count).sum(axis=1) - params["exposure"]},
            {
                "type": "ineq",
                "fun": lambda w: (
                    np.r_[turnover, [params["optimization_turnover"]] * (periods - 1)] - movements(w).sum(axis=1)
                ),
            },
        ],
        options={"maxiter": params["solver_iterations"], "ftol": params["solver_tolerance"]},
    )
    if not result.success or not np.isfinite(result.x).all():
        raise fail("solver_failed", str(result.message))
    return result.x[:count], {"objective": float(result.fun), "iterations": int(result.nit), "periods": periods}


def _validate_ambiguity(returns, previous, params, turnover):
    cut = int(len(returns) * (1 - params["ambiguity_validation_fraction"]))
    training, validation = returns[:cut], returns[cut:]
    if len(training) < 2 or len(validation) < 2:
        raise fail("solver_failed", "ambiguity calibration requires a chronological validation block")
    trials = []
    for radius in params["ambiguity_grid"]:
        weights, _ = _tail_allocation(training, previous, params, turnover, radius)
        losses = -validation @ weights
        quantile = np.quantile(losses, params["tail_probability"])
        cvar = quantile + np.maximum(losses - quantile, 0).mean() / (1 - params["tail_probability"])
        trials.append({"radius": radius, "validation_cvar": float(cvar)})
    return min(trials, key=lambda row: (row["validation_cvar"], row["radius"]))["radius"], trials


def estimate_allocation(method, names, returns, matrix, frame, params) -> tuple[np.ndarray, dict[str, Any]]:
    current = frame.account.get("weights", {})
    previous = np.asarray([current.get(name, 0.0) for name in names])
    exits = sum(float(value) for name, value in current.items() if name not in names)
    turnover = params["optimization_turnover"] - exits
    if turnover < 0 or len(names) * params["max_weight"] < params["exposure"] - params["solver_tolerance"]:
        raise fail("solver_failed", "allocation constraints cannot fund the target exposure")
    estimates = returns.mean().to_numpy() * (1 - params["mean_shrinkage"])
    details: dict[str, Any] = {}
    if method == "black_litterman":
        estimates, details = black_litterman(names, matrix, frame, params)
    if method in {"min_cvar", "robust_cvar"}:
        radius = params["ambiguity_radius"] if method == "robust_cvar" else 0
        if method == "robust_cvar" and params["ambiguity_grid"]:
            radius, trials = _validate_ambiguity(returns.to_numpy(), previous, params, turnover)
            details["ambiguity_validation"] = trials
        solution, solver = _tail_allocation(returns.to_numpy(), previous, params, turnover, radius)
    else:
        solution, solver = _smooth_allocation(method, estimates, matrix, previous, params, turnover)
        if method == "mean_variance" and params["frontier_risk_multipliers"]:
            points = []
            for multiplier in params["frontier_risk_multipliers"]:
                compared, _ = _smooth_allocation(
                    method,
                    estimates,
                    matrix,
                    previous,
                    {**params, "risk_aversion": params["risk_aversion"] * multiplier},
                    turnover,
                )
                points.append(
                    {
                        "risk_aversion_multiplier": multiplier,
                        "estimated_return": float(compared @ estimates),
                        "estimated_volatility": float(np.sqrt(compared @ matrix @ compared)),
                    }
                )
            details["efficient_frontier"] = points
    used = float(np.abs(solution - previous).sum()) + exits
    tolerance = params["solver_tolerance"] ** 0.5
    if (
        not np.isfinite(solution).all()
        or min(solution) < -tolerance
        or max(solution) > params["max_weight"] + tolerance
        or abs(float(solution.sum()) - params["exposure"]) > tolerance
        or used > params["optimization_turnover"] + tolerance
    ):
        raise fail("solver_failed", "solution violates allocation bounds")
    return np.clip(solution, 0, params["max_weight"]), {
        **details,
        "solver": solver,
        "estimated_daily_returns": estimates.tolist(),
        "turnover": used,
        "as_of": frame.as_of,
    }


def strategic_weights(names, frame, params):
    targets = {
        name: min(params["strategic_weights"].get(name, 0.0) * params["exposure"], params["max_weight"])
        for name in names
    }
    current = frame.account.get("weights", {})
    if (
        current
        and max(abs(current.get(name, 0) - targets.get(name, 0)) for name in set(targets) | set(current))
        <= params["drift_band"]
    ):
        targets = {name: current.get(name, 0) for name in names}
    return {name: weight for name, weight in targets.items() if weight}
