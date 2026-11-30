"""Group pool choices and describe them without loading candidate data."""

from dataclasses import dataclass

from src.engine.backtest.pools import WORKFLOW_POOL_SOURCE, pool_settings
from src.engine.backtest.preset_catalog import market_presets, preset_config

CATEGORIES = {
    "existing": "已有股票池",
    "workflow": "快速流程测试",
    "self_test": "策略自测",
    "paper": "论文复现",
}


@dataclass(frozen=True)
class PoolChoice:
    label: str
    source: str
    category: str
    group: str
    description: str


def pool_choices(market: str, available: list[tuple[str, str]], native: bool, symbol_limit: int) -> list[PoolChoice]:
    config = preset_config()
    display = config["picker"]
    presets = market_presets(market)
    choices = []
    for label, source in available:
        if preset := presets.get(source):
            label, group = _preset_labels(config, preset, source)
            description = _preset_description(config, preset, group, native, symbol_limit)
            choices.append(PoolChoice(label, source, preset["kind"], group, description))
        elif source == WORKFLOW_POOL_SOURCE:
            settings = pool_settings()[WORKFLOW_POOL_SOURCE]
            target = settings["native_limit"] if native else len(settings["markets"][market])
            count_label = "标的上限" if native else "固定标的数"
            description = _details([("适用场景", display["workflow"]), (count_label, str(target))])
            choices.append(PoolChoice(label, source, "workflow", "", description))
        else:
            key = source.partition(":")[0]
            description = _details([("股票池来源", display["existing"].get(key, ""))])
            choices.append(PoolChoice(label, source, "existing", "", description))
    return choices


def _preset_labels(config, preset, source):
    if preset["kind"] == "self_test":
        return config["stress_labels"].get(preset.get("regime"), "全区间"), config["sizes"][preset["size"]]["label"]
    paper_key = source.removeprefix("preset:").rsplit("_", 1)[0]
    return config["picker"]["universe"][preset["universe"]], config["papers"][paper_key]["label"]


def _preset_description(config, preset, group, native, symbol_limit):
    display = config["picker"]
    universe = preset["universe"]
    basis = display["universe"].get(universe, display["fixed_basket"])
    rows = [
        ("市场", display["market"][preset["market"]]),
        ("成分来源", basis),
        ("预设日期", _period(preset["dates"])),
        ("参考基准", display["benchmark"][preset["benchmark"]]),
    ]
    if preset["kind"] == "self_test":
        size = preset["size"]
        regime = preset.get("regime") or "full"
        rows.insert(0, ("适用场景", display["purpose"][size]))
        rows.insert(2, ("区间用途", display["scenario"][regime]))
        rows.append(("固定标的数" if size == "small" else "目标标的数", str(preset["count"])))
        if preset["count"] > symbol_limit:
            rows.append(("标的上限", str(symbol_limit)))
    else:
        rows.append(("预测周期（交易日）", " / ".join(map(str, preset["horizon"]))))
        if timing := display["timing"].get(preset.get("timing")):
            rows.append(("论文信号时点", timing))
        rows.append(("论文来源", f"[{group}]({preset['source']})"))
    if not preset.get("regime"):
        rows.extend(
            (label, _period(preset[key]))
            for key, label in (
                ("train", "训练区间"),
                ("validation", "验证区间"),
                ("warmup", "预热区间"),
                ("test", "评估区间"),
            )
            if preset.get(key)
        )
    if universe == "hsci":
        rows.append(("数据要求", display["data"]["hsci"]))
    elif native:
        rows.append(("数据要求", display["data"]["native"]))
    elif preset.get("size") == "small" and preset["market"] != "US":
        rows.append(("行情来源", display["data"]["market"]))
    else:
        rows.append(("公开归档覆盖", _period(config["reference_archive"]["coverage"])))
    if preset["kind"] == "paper":
        rows.append(("复现状态", display["data"]["paper"]))
    return _details(rows)


def _period(dates):
    return " – ".join(dates)


def _details(rows: list[tuple[str, str]]) -> str:
    return "  \n".join(f"**{name}**　{value}" for name, value in rows if value)
