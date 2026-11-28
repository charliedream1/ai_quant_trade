"""Normalize the published five-level Tencent quote fields."""

from math import isfinite

LEVELS = 5
TENCENT_BID_START = 9
TENCENT_ASK_START = 19


def _positive(text: str) -> float | None:
    try:
        value = float(text)
    except (ValueError, TypeError):
        return None
    return value if isfinite(value) and value > 0 else None


def tencent_depth(fields: list[str], *, size_unit: str) -> dict:
    """Preserve absent levels and preserve published prices with unknown size."""

    def read_levels(start):
        levels = []
        for offset in range(start, start + LEVELS * 2, 2):
            values = fields[offset : offset + 2]
            price = _positive(values[0]) if values else None
            size = _positive(values[1]) if price is not None and len(values) == 2 else None
            levels.append({"price": price, "size": int(size) if size is not None and size.is_integer() else size})
        return levels

    return {"bid": read_levels(TENCENT_BID_START), "ask": read_levels(TENCENT_ASK_START), "size_unit": size_unit}
