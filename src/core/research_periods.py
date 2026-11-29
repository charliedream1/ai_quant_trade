"""Shared validation for chronological training, validation, and test windows."""

from datetime import date

PHASES = ("train", "validation", "test")


def research_periods(values):
    try:
        start, train_end, valid_start, valid_end, test_start, test_end = (
            date.fromisoformat(str(value).strip()).isoformat() for value in values
        )
    except ValueError as exc:
        raise ValueError("请填写训练、验证和测试各自的起止日期") from exc
    if not start <= train_end < valid_start <= valid_end < test_start <= test_end:
        raise ValueError("训练、验证和测试区间必须依次排列且互不重叠")
    return dict(zip(PHASES, [(start, train_end), (valid_start, valid_end), (test_start, test_end)], strict=True))
