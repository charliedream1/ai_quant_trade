"""Inspectable financial sections reuse one frozen company snapshot."""

from datetime import date

import pandas as pd

from src.engine.economics.config import economics_config

from .home_config import color
from .home_data import number
from .home_tables import _cell_style, home_styled_frame


def financial_disclosures(snapshot):
    columns = ["报告期", "公告日期", "类型", "已收录指标", "来源", "来源链接"]
    if not snapshot or snapshot.get("kind") != "fundamentals":
        return "读取财务数据后显示披露记录。", pd.DataFrame(columns=columns)
    config = economics_config()
    definitions = config["fields"]
    rows = []
    for period in reversed(snapshot["periods"]):
        groups: dict[tuple[str, str], list[str]] = {}
        for key, item in period["origins"].items():
            if key in definitions:
                pair = item["statement"], item.get("announcement_date") or ""
                groups.setdefault(pair, []).append(definitions[key]["label"])
        for (statement, announced), fields in sorted(groups.items(), key=lambda pair: pair[0][1], reverse=True):
            source = snapshot["sources"].get(statement, {})
            rows.append(
                (
                    period["report_period"],
                    announced or "未提供",
                    config["statements"].get(statement, {}).get("label", statement),
                    "、".join(fields),
                    source.get("source"),
                    source.get("url"),
                )
            )
    dates = sum(row[1] != "未提供" for row in rows)
    return f"收录 {len(rows)} 条报表记录，其中 {dates} 条附有来源公告日期。", pd.DataFrame(rows, columns=columns)


def _prior_period(current, periods):
    def same_period(value):
        try:
            return date.fromisoformat(value).month
        except (TypeError, ValueError):
            return None

    period = current["report_period"]
    month = same_period(period)
    candidates = [
        row
        for row in periods
        if month is not None
        and row["report_period"][:4].isdigit()
        and int(row["report_period"][:4]) == int(period[:4]) - 1
        and same_period(row["report_period"]) == month
    ]
    return max(candidates, key=lambda row: row["report_period"], default=None)


def _difference(value, reference):
    value, reference = number(value), number(reference)
    return None if value is None or reference is None else value - reference


def color_financial_peers(frame, symbols):
    if frame.empty or len(symbols) < 2:
        return frame
    styles = pd.DataFrame("", index=frame.index, columns=frame.columns)
    for index, row in frame.iterrows():
        peers = {name: value for name in symbols if (value := number(row.get(name))) is not None}
        if len(peers) < 2 or min(peers.values()) == max(peers.values()):
            continue
        low, high = min(peers.values()), max(peers.values())
        for name, value in peers.items():
            styles.loc[index, name] = _cell_style(color("blue"), (value - low) / (high - low))
    return frame.style.apply(lambda _: styles, axis=None).format(dict.fromkeys(symbols, "{:,.2f}"), na_rep="—")


def financial_sections(snapshot):
    """Return the complete section set for existing report and test callers."""
    cfg = economics_config()["ui"]["financial_sections"]
    rows = [financial_section(snapshot, index)[0] for index in range(len(cfg))]
    history, note = financial_section(snapshot, len(cfg))
    return [*rows, history, note]


def financial_section(snapshot, index):
    cfg = economics_config()
    columns = ["指标", "报告期", "数值", "单位", "与上年同期差值", "状态"]
    if snapshot and snapshot.get("balance_error"):
        return pd.DataFrame(columns=columns), "资产负债表暂不可用 · " + str(snapshot["balance_error"])
    if not snapshot or snapshot.get("kind") != "fundamentals":
        return pd.DataFrame(columns=columns), "选择证券后点击读取数据。"
    sections = cfg["ui"]["financial_sections"]
    balance_index = list(sections).index("Balance sheet")
    partial = snapshot.get("partial_balance")
    if partial and index != balance_index:
        return pd.DataFrame(columns=columns), "资产负债表已就绪，正在等待其他财务来源。"
    selected = snapshot["selected"]
    prior = _prior_period(selected, snapshot["periods"])
    definitions = {**cfg["fields"], **cfg["derived"]}
    if 0 <= index < len(sections):
        keys = list(sections.values())[index]
        frame = home_styled_frame(
            pd.DataFrame(
                [
                    {
                        "指标": definitions[key]["label"],
                        "报告期": selected["report_period"],
                        "数值": selected["metrics"].get(key),
                        "单位": definitions[key]["unit"],
                        "与上年同期差值": _difference(selected["metrics"].get(key), prior["metrics"].get(key))
                        if prior
                        else None,
                        "状态": selected["statuses"].get(
                            key, "available" if selected["metrics"].get(key) is not None else "missing"
                        ),
                    }
                    for key in keys
                ],
                columns=columns,
            ),
            extra_signed_columns=("与上年同期差值",),
            scale_group="指标",
        )
    else:
        frame = pd.DataFrame([{"报告期": row["report_period"], **row["metrics"]} for row in snapshot["periods"]])
    if index == balance_index:
        source = snapshot.get("sources", {}).get("balance")
        if not source or "balance" in selected.get("missing_statements", []):
            return frame, "该报告期没有可用的资产负债表。"
        prefix = f"资产负债表 · {selected['report_period']} · {source.get('source') or '来源未知'}"
        if partial:
            return frame, prefix + " · 其他财务来源仍在加载。"
    else:
        prefix = ""
    valuation = snapshot.get("valuation", {})
    note = (
        "有符号色阶表示同一指标相比上年同期的变化，零值和缺失值不着色。"
        "同行概览用蓝色深浅比较同一指标。利润与现金流按报表标明的累计、单季或滚动口径展示。估值状态 "
        + str(valuation.get("status"))
        + "，报价时间 "
        + str(valuation.get("updated_at") or "unavailable")
        + "。"
    )
    return frame, f"{prefix} · {note}" if prefix else note
