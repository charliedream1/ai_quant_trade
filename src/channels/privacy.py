"""Outbound text omits credentials and local filesystem addresses."""

import ipaddress
import re
from urllib.parse import urlsplit

from src.core.redaction import redact_text


def safe_text(value: object, limit: int) -> str:
    text = redact_text(str(value))
    text = re.sub(r"(?i)\b[A-Z]:[\\/][^\s\"'<>]+", "[local path]", text)
    text = re.sub(
        r"(?<![:\w])/(?:home|Users|tmp|var|opt|mnt|private|root|etc|srv|workspace|Volumes)/[^\s\"'<>]+",
        "[local path]",
        text,
    )
    text = re.sub(r"\\\\[^\s\"'<>]+", "[local path]", text)
    text = re.sub(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+@", r"\1[credentials]@", text)
    text = re.sub(
        r"""(?i)(["']?(?:api[_-]?key|token|password|secret|authorization)["']?\s*[:=]\s*["']?)[^"',;\s}]+""",
        r"\1[redacted]",
        text,
    )
    text = re.sub(r"https?://[^\s\"'<>]+", _public_url, text)
    return text[:limit]


def _public_url(match):
    value = match.group()
    try:
        host = urlsplit(value).hostname or ""
        if host.lower() == "localhost" or host.lower().endswith((".local", ".internal", ".localhost")):
            return "[private address]"
        try:
            if not ipaddress.ip_address(host).is_global:
                return "[private address]"
        except ValueError:
            pass
        return value
    except ValueError:
        return "[invalid address]"
