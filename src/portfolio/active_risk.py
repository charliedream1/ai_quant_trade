"""Report benchmark-relative constraints again after independent risk reductions."""

import numpy as np

from src.portfolio.allocation import covariance, returns_panel


def active_risk(weights: dict, frame, params: dict) -> dict:
    names = sorted(
        s
        for s, m in frame.metadata.items()
        if m.get("benchmark") and m["benchmark"]["benchmark_id"] == params["benchmark_id"]
    )
    if not names:
        return {"available": False, "reason": "missing_benchmark"}
    try:
        matrix = (
            covariance(returns_panel(frame, names, params["window"], params["min_observations"]), params["shrinkage"])
            * params["annual_periods"]
        )
    except ValueError:
        return {"available": False, "reason": "missing_covariance"}
    benchmark = np.asarray([frame.metadata[s]["benchmark"]["weight"] for s in names])
    actual = np.asarray([weights.get(s, 0) for s in names])
    delta = actual - benchmark
    beta = np.asarray([frame.metadata[s]["benchmark"]["beta"] for s in names])
    size = np.asarray([frame.metadata[s]["benchmark"]["size_exposure"] for s in names])
    sectors = sorted({frame.metadata[s].get("sector", "") for s in names})
    sector_active = {
        sector: float(sum(delta[i] for i, s in enumerate(names) if frame.metadata[s].get("sector") == sector))
        for sector in sectors
    }
    te = float(np.sqrt(max(0, delta @ matrix @ delta)))
    epsilon = max(params["solver_tolerance"] * 10, np.finfo(float).eps ** 0.5)
    satisfied = (
        abs(float(actual.sum()) - 1) <= epsilon
        and te <= params["tracking_error_limit"] + epsilon
        and np.max(np.abs(delta)) <= params["max_active_weight"] + epsilon
        and abs(float(delta @ beta)) <= params["beta_active_limit"] + epsilon
        and abs(float(delta @ size)) <= params["size_active_limit"] + epsilon
        and all(abs(v) <= params["sector_active_limit"] + epsilon for v in sector_active.values())
    )
    return {
        "available": True,
        "scope": "post_risk_target",
        "tracking_error_ex_ante": te,
        "active_beta": float(delta @ beta),
        "active_size": float(delta @ size),
        "sector_active": sector_active,
        "cash_target": float(1 - actual.sum()),
        "mandate_satisfied_after_risk": bool(satisfied),
        "policy": "Hard risk limits take priority; deviations are explicit",
    }
