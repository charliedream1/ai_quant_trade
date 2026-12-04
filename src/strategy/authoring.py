"""Generate and validate a strategy artifact without importing generated source."""

import inspect
import json
import os
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from json_repair import repair_json

from src.agent.cli_catalog import require_free_workbuddy_model
from src.core.config import get_settings
from src.core.exceptions import BusinessError
from src.core.paths import project_file
from src.core.redaction import redact_text
from src.engine.market.model_graph.generation import complete_workbuddy
from src.observability.instrumentation import traced
from src.observability.runtime import current_observation
from src.strategy.composition.config import config, template
from src.strategy.composition.validation import compile_plan
from src.strategy.strategy_base import StrategyBase
from src.strategy.validator import StrategyValidator


@lru_cache(maxsize=1)
def settings() -> dict[str, Any]:
    path = project_file("egs/config/strategies/strategy_authoring.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def prompt_for(requirement: str, output: str) -> str:
    if output == "python":
        contract = {
            "strategy_base": inspect.getsource(StrategyBase),
            "example": project_file("egs/examples/strategy_examples/dual_ma_strategy.py").read_text(encoding="utf-8"),
        }
    else:
        cfg = config()
        contract = {
            "components": {
                key: [row["kind"], row.get("label"), row.get("defaults", {})] for key, row in cfg["components"].items()
            },
            "portfolios": cfg["portfolios"],
            "portfolio_defaults": cfg["defaults"]["portfolio"],
            "risk_defaults": cfg["defaults"]["risk"],
            "execution_defaults": cfg["defaults"]["execution"],
            "markets": list(cfg["defaults"]["instruments"]),
            "example": template("rule_trend"),
        }
    return json.dumps({"output": output, "requirement": requirement, "contract": contract}, ensure_ascii=False)


def validate_response(text: str, output: str) -> dict[str, Any]:
    """Return the validated artifact or the questions needed to generate it."""
    messages = settings()["messages"]
    value = repair_json(text, return_objects=True)
    if not isinstance(value, dict):
        raise ValueError(messages["response"])
    summary, questions = value.get("summary"), value.get("questions", [])
    if (
        not isinstance(summary, str)
        or not isinstance(questions, list)
        or not all(isinstance(question, str) and question.strip() for question in questions)
    ):
        raise ValueError(messages["response"])
    summary = summary.strip()
    if questions:
        return {"status": "clarification", "summary": "\n".join([summary, *questions]).strip()}
    if output == "python":
        source = value.get("source")
        if not isinstance(source, str):
            raise ValueError(messages["python"])
        try:
            checked = StrategyValidator().validate_source(source)
        except (BusinessError, ValueError, TypeError, RecursionError):
            raise ValueError(messages["python"]) from None
        if checked["adapter_type"] != "strategy_base_class" or "bar" not in checked["capabilities"]:
            raise ValueError(messages["python"])
        return {"status": "completed", "summary": summary, "artifact": source.strip() + "\n"}
    definition = value.get("definition")
    market = value.get("market")
    try:
        if not isinstance(definition, dict) or market not in config()["defaults"]["instruments"]:
            raise ValueError
        plan = compile_plan(definition)
        if not (plan["nodes"] or plan["sleeves"]):
            raise ValueError
        for variant in (definition.get("variants") or {}).keys() - {"baseline"}:
            compile_plan(definition, variant=variant)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise ValueError(messages["graph"]) from None
    return {
        "status": "completed",
        "summary": summary,
        "market": market,
        "artifact": yaml.safe_dump(definition, allow_unicode=True, sort_keys=False),
    }


@traced("llm.strategy_authoring", "generation")
def generate(requirement: str, output: str, directory: Path, cancelled: Callable[[], bool]) -> dict[str, Any]:
    cfg = settings()
    if get_settings().data_mode == "mock" and os.environ.get("ALL_IN_ONE_ENABLE_REAL_CLI", "").lower() not in {
        "1",
        "true",
        "yes",
    }:
        raise ValueError(cfg["messages"]["cli_disabled"])
    result = complete_workbuddy(
        prompt_for(redact_text(requirement), output),
        model=require_free_workbuddy_model(),
        directory=directory,
        cancelled=cancelled,
        system_prompt=project_file(cfg["skill"]).read_text(encoding="utf-8"),
        max_output_chars=cfg["limits"]["response_chars"],
        temp_directory=directory,
    )
    current_observation().finish(model=result["model"], usage=result["usage"])
    return {**result, "text": redact_text(result["text"])}
