"""Idea and implementation stages see only discovery evidence, never validation labels."""

from src.core.repository import json_loads
from src.core.timeutil import utc_now_iso

from .agents import AgentSession
from .config import digest, invalid
from .factors import market_panel, validate_expression
from .mining import discover_local, hypothesis_for, model_candidate, rank_discovery, signed, training_fitness
from .pit import known_documents
from .research import label_panel
from .store import LOCK, AlphaStore
from .studies import add_candidate, candidate_failure


def research_evidence(study: dict) -> dict:
    cfg = study["config"]
    return {
        "purpose": cfg["purpose"],
        "batch_size": cfg["batch_size"],
        "policy": cfg["policy"],
        "discovery_end": cfg["splits"]["train"][-1],
        "validation_and_holdout_labels": "not_available",
    }


def discover(store: AlphaStore, study: dict, session: AgentSession, emit) -> dict:
    cfg = study["config"]
    catalog = {"fields": cfg["fields"], "operators": cfg["operators"], "max_window": cfg["limits"]["max_window"]}
    # Historical runs cannot consult research memories created after discovery time.
    cutoff = cfg["splits"]["train"][-1]
    dataset = store.get("alpha_datasets", study["dataset_id"])
    training_history = {
        symbol: [row for row in rows if row["date"] <= cutoff] for symbol, rows in dataset["payload"]["history"].items()
    }
    training = market_panel(training_history, dataset["payload"].get("metadata"))
    preset = cfg.get("mining")
    if preset and preset["kind"] != "agent":
        return discover_local(store, study, training, emit, add_candidate)
    existing = store.list("alpha_candidates", study["id"])
    remaining = cfg["batch_size"] - len(existing)
    local_method = preset.get("local_model") if preset else None
    idea_slots = remaining - int(bool(local_method))
    if idea_slots < 1:
        raise invalid("预登记候选预算不足")
    summaries = {
        field: {
            "observations": int(frame.count().sum()),
            "missing": int(frame.isna().sum().sum()),
            "first_date": str(frame.index[0]),
            "last_date": str(frame.index[-1]),
            "median": float(frame.stack().median()) if frame.count().sum() else None,
        }
        for field, frame in training.items()
    }
    research = {
        **research_evidence(study),
        "training_summary": summaries,
        "symbols": sorted(training_history),
        "limitations": dataset["payload"]["limitations"],
    }
    research["batch_size"] = idea_slots
    if preset:
        research["method"] = preset["id"]
    memories = store.repo.db.query(
        "SELECT name,mode,status,created_at FROM alpha_studies WHERE created_at<=? AND id<>? ORDER BY id DESC LIMIT 20",
        (cutoff, study["id"]),
    )
    if cfg.get("memory_dataset_id"):
        memory = store.get("alpha_datasets", cfg["memory_dataset_id"])
        memories.extend(known_documents(memory["payload"]["documents"], cutoff + "T00:00:00+00:00"))
    if preset and preset["id"] == "factor_miner":
        memories.extend(
            {"hypothesis": row["hypothesis"], "training_statistics": row["implementation"]["training_statistics"]}
            for row in existing
            if row["implementation"].get("training_statistics")
        )
    response = session.run("idea", {"catalog": catalog, "research": research, "memory": memories}, cfg["purpose"])
    ideas = response.get("ideas")
    if not isinstance(ideas, list) or not 1 <= len(ideas) <= idea_slots:
        raise invalid("Idea Person返回的假设数量为空或超过剩余预算")
    identifiers = []
    seeds = []
    seen = {digest(row["implementation"].get("expression")) for row in existing}
    labels = label_panel(training["open"], cfg["policy"]["horizon"], cfg["splits"]["train"]) if preset else None
    for hypothesis in ideas:
        if not isinstance(hypothesis, dict):
            raise invalid("假设必须为对象")
        try:
            implementation = session.run(
                "implement",
                {"catalog": catalog, "hypothesis": hypothesis, "research": research},
                cfg["purpose"],
            )
            if preset and not candidate_failure(study, hypothesis, implementation):
                expression = signed(implementation["expression"], hypothesis["direction"])
                if preset["id"] == "alpha_agent" and digest(implementation["expression"]) in seen:
                    implementation = {"unsupported": "Expression duplicates an existing candidate."}
                else:
                    seen.add(digest(implementation["expression"]))
                    implementation["training_statistics"] = training_fitness(
                        expression, training, labels, cfg["policy"]["min_assets"]
                    )
                    seeds.append((hypothesis["title"], hypothesis["mechanism"], expression))
        except Exception as exc:
            if session.cancelled():
                raise
            implementation = {"unsupported": str(exc)}
        if preset and preset["id"] == "quanta_alpha":
            continue
        candidate = add_candidate(store, study["id"], hypothesis, implementation, "ai")
        identifiers.append(candidate["id"])
        emit("implementation", {"candidate_id": candidate["id"], "status": candidate["status"]})
    if preset and preset["id"] == "quanta_alpha":
        ranked = rank_discovery(study, training, seeds, emit)
        if not ranked:
            raise invalid("演化搜索没有通过覆盖率要求的候选")
        for title, rationale, expression, score in ranked[:remaining]:
            hypothesis = hypothesis_for(title, rationale, validate_expression(expression), cfg["policy"])
            candidate = add_candidate(
                store,
                study["id"],
                hypothesis,
                {
                    **hypothesis,
                    "expression": expression,
                    "alignment": "Bounded evolution with discovery-only fitness.",
                    "training_statistics": score,
                },
                "ai",
            )
            identifiers.append(candidate["id"])
    if local_method and not seeds:
        raise invalid("没有通过技术检查的因子可用于联合训练")
    if local_method:
        emit("local_training", {"method": local_method, "status": "started"})
        hypothesis, implementation = model_candidate(study, training, local_method, [row[2] for row in seeds])
        candidate = add_candidate(store, study["id"], hypothesis, implementation, "local")
        identifiers.append(candidate["id"])
        emit("local_training", {"candidate_id": candidate["id"], "method": local_method})
    return {"candidate_ids": identifiers, "validation_visible_to_agents": False}


def reserve_holdout(store: AlphaStore, study_id: int, candidate_id: int) -> dict:
    with LOCK, store.repo.db.transaction():
        study = store.get("alpha_studies", study_id)
        if study["status"] != "validated" or not any(
            row["candidate_id"] == candidate_id and row.get("passed") for row in study["result"].get("validation", [])
        ):
            raise invalid("只有冻结验证通过的候选可以一次性使用留出")
        dataset = store.get("alpha_datasets", study["dataset_id"])
        symbols, days = sorted(dataset["payload"]["history"]), study["config"]["splits"]["holdout"]
        previous = store.repo.db.query(
            "SELECT * FROM alpha_holdouts WHERE market=? AND start_date<=? AND end_date>=?",
            (study["config"]["market"], days[-1], days[0]),
        )
        if any(set(symbols) & set(json_loads(row["symbols"], [])) for row in previous):
            raise invalid("相同证券和重叠留出日期已经消费，换项目或改文件名不能重新解锁")
        store.repo.insert(
            "alpha_holdouts",
            {
                "study_id": study_id,
                "candidate_id": candidate_id,
                "market": study["config"]["market"],
                "symbols": symbols,
                "start_date": days[0],
                "end_date": days[-1],
                "created_at": utc_now_iso(),
            },
        )
        store.event(
            study_id, "holdout_reserved", {"candidate_id": candidate_id, "start_date": days[0], "end_date": days[-1]}
        )
        return store.transition(study_id, {"validated"}, "testing")
