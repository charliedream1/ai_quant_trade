"""Compact, escaped source information derived from the displayed data."""

from functools import lru_cache
from html import escape
from math import isnan

from src.core.workspace_config import workspace_config
from src.engine.economics.config import economics_config, macro_indicator_guide


def risk_footer():
    texts = workspace_config()["risk_notice"]
    return (
        '<footer class="investment-risk">'
        + "".join(f'<span lang="{lang}" class="no-i18n">{escape(text)}</span>' for lang, text in texts.items())
        + "</footer>"
    )


def source_footer(*parts):
    values = [escape(str(part)) for part in dict.fromkeys(parts) if part]
    return '<small class="research-data-source">数据来源 · ' + (" · ".join(values) or "等待加载数据") + "</small>"


def row_sources(rows):
    latest_by_source: dict[str, str] = {}
    for row in rows:
        source = next(
            (
                value.strip()
                for key in ("data_source", "source", "org")
                if isinstance(value := row.get(key), str) and value.strip()
            ),
            "",
        )
        if not source:
            continue
        stamp = next(
            (
                str(value)
                for key in ("updated_at", "published_at", "publish_date")
                if (value := row.get(key)) and not (isinstance(value, float) and isnan(value))
            ),
            "",
        )
        latest_by_source[source] = max(stamp, latest_by_source.get(source, ""))
    return [" · ".join(filter(None, (source, stamp))) for source, stamp in list(latest_by_source.items())[:8]]


def table_sources(frame):
    if frame is None or not hasattr(frame, "to_dict"):
        return source_footer()
    return source_footer(*row_sources(frame.to_dict(orient="records")))


def economic_sources(snapshot):
    metadata = (snapshot or {}).get("sources", {})
    return source_footer(
        *(
            " · ".join(str(source[key]) for key in ("source", "url", "checked_at") if source.get(key))
            for source in metadata.values()
        )
    )


@lru_cache(maxsize=1)
def macro_guide():
    guide = macro_indicator_guide()
    markup = []
    for key, series in economics_config()["macro"].items():
        details = []
        for locale in ("zh", "en"):
            description, increase, decrease = map(escape, guide[locale][key])
            label = escape(series["label"]) if locale == "zh" else key.upper().replace("_", " ")
            source = escape(guide["methodology"][key], quote=True)
            details.append(
                f'<details lang="{locale}" class="macro-explanation no-i18n"><summary title="{description}">'
                f'<strong>{label}</strong><span class="macro-definition">{description}</span></summary>'
                f"<p>{increase} {decrease} "
                f'<a href="{source}" target="_blank" rel="noopener noreferrer">'
                f"{'统计口径' if locale == 'zh' else 'Methodology'}</a></p></details>"
            )
        markup.extend(details)
    return '<div class="macro-indicator-guide">' + "".join(markup) + "</div>"
