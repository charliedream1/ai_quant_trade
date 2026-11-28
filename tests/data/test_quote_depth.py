"""Preserve provider order and unavailable values in five-level depth."""

from src.data.quote_depth import tencent_depth


def test_depth_preserves_rank_and_missing_size():
    fields = [""] * 29
    fields[9:19] = ["10.20", "120", "10.19", "", "10.18", "0", "10.17", "2", "10.16", "9"]
    fields[19:29] = ["10.21", "15", "10.22", "1", "0", "300", "NaN", "4", "10.25", "-1"]
    book = tencent_depth(fields, size_unit="lots")
    assert book["size_unit"] == "lots"
    assert [level["price"] for level in book["bid"]] == [10.20, 10.19, 10.18, 10.17, 10.16]
    assert [level["size"] for level in book["bid"]] == [120, None, None, 2, 9]
    assert book["ask"] == [
        {"price": 10.21, "size": 15},
        {"price": 10.22, "size": 1},
        {"price": None, "size": None},
        {"price": None, "size": None},
        {"price": 10.25, "size": None},
    ]
