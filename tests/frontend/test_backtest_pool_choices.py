"""Verify market-specific pool grouping and previews before data loading."""

import pytest

from src.engine.backtest.preset_catalog import market_presets
from src.frontend.features.backtest_pool_choices import pool_choices


@pytest.mark.parametrize(("market", "paper_count"), [("CN", 4), ("US", 3), ("HK", 3)])
def test_preset_groups_preserve_all_market_choices(market, paper_count):
    presets = market_presets(market)
    available = [(preset["label"], source) for source, preset in presets.items()]
    choices = pool_choices(market, available, native=False, symbol_limit=1000)

    assert {item.source for item in choices} == set(presets)
    self_test = [item for item in choices if item.category == "self_test"]
    for group in ("小池", "中池", "大池"):
        grouped = [item for item in self_test if item.group == group]
        assert {item.label for item in grouped} == {"全区间", "熊市", "牛市", "混合"}
        assert len({item.description for item in grouped}) == 4
    papers = [item for item in choices if item.category == "paper"]
    assert len(papers) == paper_count
    assert all("复现状态" in item.description and "https://arxiv.org/" in item.description for item in papers)


def test_preview_shows_data_and_engine_limits():
    available = [
        ("Workflow", "workflow_test"),
        ("Large", "preset:hk_large"),
        ("Hang Seng Composite", "preset:cog_alpha_hsci"),
    ]
    workflow, large, paper = pool_choices("HK", available, native=False, symbol_limit=200)
    assert workflow.category == "workflow"
    assert "固定标的数**　2" in workflow.description
    assert "目标标的数**　500" in large.description
    assert "标的上限**　200" in large.description
    assert "需要先导入恒生综合指数的历史成分和行情" in large.description
    assert paper.group == "CogAlpha"
    assert "恒生综合指数" in paper.description
    assert "预热区间" not in paper.description


def test_native_preview_uses_registered_dataset_prices():
    [choice] = pool_choices("US", [("Workflow", "preset:us_small")], native=True, symbol_limit=1000)
    assert "名单与所选 Qlib 数据集取交集" in choice.description
    assert "公开归档覆盖" not in choice.description
