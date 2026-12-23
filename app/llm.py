from __future__ import annotations

import threading
from typing import Any

from .config import Settings
from .extraction import fallback_extract_fields, parse_llm_json
from .messages import build_system_notice, humanize_llm_error
from .schemas import merge_fields, normalize_fields


_USAGE_LOCK = threading.Lock()
_LLM_USAGE = {
    "calls": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0,
}


def reset_llm_usage() -> None:
    with _USAGE_LOCK:
        for key in _LLM_USAGE:
            _LLM_USAGE[key] = 0


def get_llm_usage() -> dict[str, int]:
    with _USAGE_LOCK:
        return dict(_LLM_USAGE)


def record_llm_usage(response: Any) -> None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return
    with _USAGE_LOCK:
        _LLM_USAGE["calls"] += 1
        _LLM_USAGE["prompt_tokens"] += int(getattr(usage, "prompt_tokens", 0) or 0)
        _LLM_USAGE["completion_tokens"] += int(getattr(usage, "completion_tokens", 0) or 0)
        _LLM_USAGE["total_tokens"] += int(getattr(usage, "total_tokens", 0) or 0)


def build_llm_messages(ocr_text: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你是企业报销票据结构化助手。只输出 JSON。字段包括 "
                "document_type, seller_name, invoice_code, invoice_number, "
                "issue_date, buyer_name, buyer_tax_id, subtotal_amount, tax_amount, "
                "total_amount, category, payment_method, line_items, confidence, notes, "
                "field_confidence。field_confidence 必须是对象，键为字段名，值为 0 到 1 "
                "之间的小数，表示你对该字段抽取结果的自评置信度。日期使用 YYYY-MM-DD，金额使用数字。"
            ),
        },
        {"role": "user", "content": ocr_text[:12000]},
    ]


def build_llm_request_options(settings: Settings, messages: list[dict[str, str]]) -> dict[str, Any]:
    options: dict[str, Any] = {
        "model": settings.llm_model,
        "response_format": {"type": "json_object"},
        "messages": messages,
        "max_tokens": settings.llm_max_tokens,
    }

    thinking = settings.llm_thinking
    if thinking in {"enabled", "disabled"}:
        options["extra_body"] = {"thinking": {"type": thinking}}
        if thinking == "enabled" and settings.llm_reasoning_effort in {"high", "max"}:
            options["reasoning_effort"] = settings.llm_reasoning_effort
        return options

    options["temperature"] = 0.1
    return options


def normalize_llm_field_confidence(value: Any) -> dict[str, float]:
    if not isinstance(value, dict):
        return {}
    normalized: dict[str, float] = {}
    for key, raw_score in value.items():
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            continue
        normalized[str(key)] = round(max(0.0, min(score, 1.0)), 2)
    return normalized


def is_retryable_llm_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    text = str(exc).lower()
    retryable_markers = (
        "timeout",
        "timed out",
        "temporarily",
        "temporary",
        "connection",
        "rate limit",
        "429",
        "500",
        "502",
        "503",
        "504",
    )
    return any(marker in text for marker in retryable_markers)


def create_chat_completion_with_retry(client: Any, options: dict[str, Any], *, attempts: int = 2) -> Any:
    last_error: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            return client.chat.completions.create(**options)
        except Exception as exc:  # pragma: no cover - exact SDK exception types vary by version
            last_error = exc
            if attempt >= attempts - 1 or not is_retryable_llm_error(exc):
                raise
    assert last_error is not None
    raise last_error


class FieldExtractor:
    def __init__(self, settings: Settings):
        self.settings = settings

    def extract(self, ocr_text: str) -> dict[str, Any]:
        fallback = fallback_extract_fields(ocr_text)
        if not self.settings.llm_api_key:
            return {
                "fields": normalize_fields(fallback),
                "source": "rules",
                "system_notices": [
                    build_system_notice(
                        "未启用 AI 字段校正，系统已使用稳定模式完成识别。",
                        level="info",
                        source="llm",
                    )
                ],
            }

        try:
            from openai import OpenAI

            client = OpenAI(
                api_key=self.settings.llm_api_key,
                base_url=self.settings.llm_base_url or None,
            )
            messages = build_llm_messages(ocr_text)
            response = create_chat_completion_with_retry(
                client,
                build_llm_request_options(self.settings, messages),
            )
            record_llm_usage(response)
            content = response.choices[0].message.content or "{}"
            llm_fields = parse_llm_json(content)
            field_confidence = normalize_llm_field_confidence(llm_fields.pop("field_confidence", {}))
            fields = merge_fields(fallback, llm_fields)
            fields["notes"].append("LLM 已参与字段校正")
            return {"fields": fields, "source": "llm", "field_confidence": field_confidence, "system_notices": []}
        except Exception as exc:
            return {
                "fields": normalize_fields(fallback),
                "source": "rules-after-llm-error",
                "system_notices": [
                    build_system_notice(
                        humanize_llm_error(exc),
                        level="warning",
                        technical_detail=exc,
                        source="llm",
                    )
                ],
            }
