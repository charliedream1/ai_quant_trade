"""Publish validated imports as ordinary immutable pipeline snapshots."""

import json
import os
from uuid import uuid4

from src.core.config import get_settings
from src.core.timeutil import utc_now_iso
from src.strategy.composition.validation import digest

from .config import policy_digest, research_config
from .validation import validate_bundle


class ResearchDataStore:
    def __init__(self):
        data_root = get_settings().data_dir.resolve()
        self.root = (data_root / "pipeline_snapshots").resolve()
        if not self.root.is_relative_to(data_root):
            raise ValueError("Research snapshots must stay inside configured data storage")

    def import_bundle(self, payload: dict) -> dict:
        if (
            len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"))
            > research_config()["limits"]["max_bytes"]
        ):
            raise ValueError("Research import exceeds the byte budget")
        value = validate_bundle(payload)
        snapshot = {
            "market": value["market"],
            "source": value["source"],
            "is_mock": value["is_mock"],
            "history": value["history"],
            "metadata": value["metadata"],
            "cash_rates": value["cash_rates"],
            "price_adjustment": "none",
            "created_at": utc_now_iso(),
            "research_contract": 1,
            "research_policy_digest": policy_digest(),
            "limitations": [
                "Imported source availability is asserted by the supplier; factual provenance still requires review"
            ],
        }
        identifier = digest(snapshot)
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / (identifier[:24] + ".json")
        temporary = target.with_name(target.name + "." + uuid4().hex + ".tmp")
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        os.replace(temporary, target)
        return self.describe(identifier)

    def describe(self, identifier: str) -> dict:
        if len(identifier) != 64 or any(c not in "0123456789abcdef" for c in identifier):
            raise ValueError("Invalid research snapshot identifier")
        target = (self.root / (identifier[:24] + ".json")).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("Research snapshot cannot escape the data directory")
        try:
            snapshot = json.loads(target.read_text(encoding="utf-8"))
        except OSError:
            raise ValueError("Research snapshot not found") from None
        if digest(snapshot) != identifier or snapshot.get("research_contract") != 1:
            raise ValueError("Research snapshot integrity or contract mismatch")
        return {
            "snapshot_id": identifier,
            "market": snapshot["market"],
            "source": snapshot["source"],
            "is_mock": snapshot["is_mock"],
            "symbols": sorted(snapshot["history"]),
            "bars": {s: len(rows) for s, rows in snapshot["history"].items()},
            "financial_records": sum(len(m.get("financials", [])) for m in snapshot["metadata"].values()),
            "benchmark_records": sum(len(m.get("benchmark_weights", [])) for m in snapshot["metadata"].values()),
            "limitations": snapshot["limitations"],
        }
