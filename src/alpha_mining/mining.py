"""Bounded discovery using registered formulas and chronological local estimators."""

from itertools import combinations

import numpy as np

from src.core.exceptions import BusinessError

from .config import config, digest, invalid
from .factors import evaluate_expression, validate_expression
from .local_models import fit_local
from .research import label_panel


def operator(name, *arguments, window=None):
    return {"op": name, "args": list(arguments), **({"window": window} if window is not None else {})}


def signed(expression, direction):
    return expression if direction == 1 else operator("neg", expression)


def recipe_expressions(settings, windows):
    for row in settings["features"]:
        field = {"field": row["field"]}
        for window in windows[:1] if row["op"] == "field" else windows:
            if row["op"] == "field":
                expression = field
            elif row["op"] == "volatility":
                expression = operator("std", operator("returns", field, window=1), window=window)
            else:
                expression = operator(row["op"], field, window=window)
            yield row["id"], row["rationale"], signed(expression, row["direction"])


def training_fitness(expression, panel, labels, minimum):
    values = evaluate_expression(expression, panel).reindex(labels.index)
    aligned = labels.notna() & values.notna()
    correlations = (
        (values.where(aligned).rank(axis=1).corrwith(labels.where(aligned).rank(axis=1), axis=1))
        .where(aligned.sum(axis=1) >= minimum)
        .dropna()
    )
    if correlations.empty:
        return None
    ranks = values.rank(axis=1, pct=True)
    movement = ranks.diff().abs().stack().mean()
    return {
        "rank_ic": float(correlations.mean()),
        "stability": float(correlations.std(ddof=0)),
        "coverage": float(aligned.to_numpy().mean()),
        "rank_turnover": float(movement) if np.isfinite(movement) else None,
        "dates": len(correlations),
    }


def rank_discovery(study, panel, rows, emit):
    cfg = study["config"]
    settings = cfg["mining"]
    policy = cfg["policy"]
    labels = label_panel(panel["open"], policy["horizon"], cfg["splits"]["train"])
    ranked = []
    seen = set()

    def evaluate(population):
        for name, rationale, expression in population:
            identity = digest(expression)
            if identity in seen:
                continue
            seen.add(identity)
            try:
                score = training_fitness(expression, panel, labels, policy["min_assets"])
            except BusinessError:
                continue
            if score is not None and score["coverage"] >= policy["min_coverage"]:
                ranked.append((name, rationale, expression, score))
        ranked.sort(key=lambda item: (-item[3]["rank_ic"], item[3]["stability"], digest(item[2])))

    evaluate(rows)
    emit("discovery_scored", {"evaluated": len(seen), "eligible": len(ranked)})
    if settings["kind"] in {"grid", "genetic"} or settings["id"] == "quanta_alpha":
        rounds = settings["generations"] if settings["kind"] == "genetic" or settings["id"] == "quanta_alpha" else 1
        for generation in range(rounds):
            parents = ranked[: settings["population"]]
            if not parents:
                break
            op = settings["genetic_operators"][generation % len(settings["genetic_operators"])]
            pairs = list(combinations(parents, 2))[: settings["population"]]
            children = [
                (
                    f"{left[0]} {op} {right[0]}",
                    left[1] + " " + right[1],
                    operator(op, operator("rank", left[2]), operator("rank", right[2])),
                )
                for left, right in pairs
            ]
            if rounds > 1:
                children.extend((f"{row[0]} polarity", row[1], operator("neg", row[2])) for row in parents)
            evaluate(children)
            emit(
                "discovery_generation", {"generation": generation + 1, "evaluated": len(seen), "eligible": len(ranked)}
            )
    return ranked


def hypothesis_for(title, rationale, fields, policy):
    return {
        "title": title,
        "mechanism": rationale,
        "fields": sorted(fields),
        "direction": 1,
        "horizon": policy["horizon"],
        "counter_hypothesis": "The apparent relationship may reflect sample noise.",
        "failure_condition": "Reject if frozen evaluation fails the specified evidence gates.",
    }


def model_candidate(study, panel, method, extra=()):
    cfg = study["config"]
    settings = cfg["mining"]
    base = [expr for _, _, expr in recipe_expressions(settings, [settings["model_window"]])]
    candidates = [*extra, *base]
    unique = {digest(expr): expr for expr in candidates}
    expressions = [
        expr
        for expr in unique.values()
        if float(evaluate_expression(expr, panel).notna().to_numpy().mean()) >= cfg["policy"]["min_coverage"]
    ]
    if not expressions:
        raise invalid("本地模型没有覆盖率满足要求的特征")
    profile = settings if settings["id"] == method else {"id": method, **config()["mining_presets"][method]}
    state = fit_local(profile, expressions, panel, study)
    fields = set().union(*(validate_expression(expr) for expr in expressions))
    hypothesis = hypothesis_for(
        profile["label"],
        "A fitted combination of causal features may improve relative return estimates.",
        fields,
        cfg["policy"],
    )
    return hypothesis, {**hypothesis, "model": state, "alignment": "Fit on matured next-open labels in training only."}


def discover_local(store, study, panel, emit, add_candidate):
    cfg = study["config"]
    settings = cfg["mining"]
    remaining = cfg["batch_size"] - len(store.list("alpha_candidates", study["id"]))
    if remaining < 1:
        raise invalid("预登记候选预算已用完")
    if settings["kind"] == "local":
        emit("local_training", {"method": settings["id"], "train_end": cfg["splits"]["train"][-1]})
        hypothesis, implementation = model_candidate(study, panel, settings["id"])
        row = add_candidate(store, study["id"], hypothesis, implementation, "local")
        return {
            "candidate_ids": [row["id"]],
            "model_calls": 0,
            "fitted_rows": implementation["model"]["sample_count"],
            "validation_visible_to_agents": False,
        }
    windows = settings["windows"] if settings["kind"] != "rules" else [settings["model_window"]]
    ranked = rank_discovery(study, panel, recipe_expressions(settings, windows), emit)
    if not ranked:
        raise invalid("没有覆盖率满足要求的因子")
    ids = []
    for title, rationale, expression, score in ranked[:remaining]:
        hypothesis = hypothesis_for(title, rationale, validate_expression(expression), cfg["policy"])
        row = add_candidate(
            store,
            study["id"],
            hypothesis,
            {
                **hypothesis,
                "expression": expression,
                "alignment": "Ranked using only the frozen discovery window.",
                "training_statistics": score,
            },
            "local",
        )
        ids.append(row["id"])
    return {"candidate_ids": ids, "model_calls": 0, "validation_visible_to_agents": False}
