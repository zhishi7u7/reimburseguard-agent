from __future__ import annotations

import re
from typing import Any


SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"\*{2,}[A-Za-z0-9]{2,}"),
    re.compile(r"(api[_\s-]*key\s*[:=]\s*)([A-Za-z0-9_\-*.]{4,})", re.IGNORECASE),
)


def redact_secret(text: str) -> str:
    cleaned = str(text or "")
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            cleaned = pattern.sub(r"\1[已脱敏]", cleaned)
        else:
            cleaned = pattern.sub("[已脱敏]", cleaned)
    return cleaned


def sanitize_technical_detail(value: Any) -> str:
    cleaned = redact_secret(str(value or "")).strip()
    lower = cleaned.lower()
    if any(token in lower for token in ("authentication", "unauthorized", "api key", "401")):
        return "AI 服务鉴权失败，敏感信息已脱敏。"
    return cleaned


def humanize_llm_error(exc: Exception | str) -> str:
    raw = str(exc or "").lower()
    if any(token in raw for token in ("authentication", "unauthorized", "api key", "401")):
        return "AI 服务暂时不可用，已自动切换到稳定模式继续处理，不影响提交流程。"
    if any(token in raw for token in ("timeout", "timed out", "read timed out")):
        return "AI 响应较慢，已自动切换到稳定模式继续处理。"
    if any(token in raw for token in ("rate limit", "429", "too many requests")):
        return "AI 服务繁忙，已自动切换到稳定模式继续处理。"
    if any(token in raw for token in ("network", "connection", "connect", "dns")):
        return "AI 服务连接暂时不稳定，已自动切换到稳定模式继续处理。"
    return "AI 服务暂时不可用，已自动切换到稳定模式继续处理。"


def build_system_notice(
    message: str,
    *,
    level: str = "info",
    technical_detail: Any = "",
    source: str = "system",
) -> dict[str, str]:
    return {
        "level": level,
        "source": source,
        "message": str(message),
        "technical_detail": sanitize_technical_detail(technical_detail),
    }


def normalize_system_notices(items: Any) -> list[dict[str, str]]:
    notices: list[dict[str, str]] = []
    if not isinstance(items, list):
        return notices
    for item in items:
        if isinstance(item, dict):
            notices.append(
                build_system_notice(
                    item.get("message") or "系统已记录一条处理提示。",
                    level=str(item.get("level") or "info"),
                    source=str(item.get("source") or "system"),
                    technical_detail=item.get("technical_detail") or item.get("detail") or "",
                )
            )
        elif str(item).strip():
            notices.append(build_system_notice(str(item).strip()))
    return notices
