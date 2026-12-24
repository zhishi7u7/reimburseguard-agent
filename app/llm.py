from __future__ import annotations

import threading
from typing import Any

from .config import Settings
from .extraction import fallback_extract_fields, parse_llm_json
from .messages import build_system_notice, humanize_llm_error
from .schemas import FIELD_KEYS, normalize_fields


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
                "field_confidence。日期使用 YYYY-MM-DD，金额使用数字。"
                "document_type 归类为“发票”“小票”或“收据”。"
                "invoice_code 只在票面明确印有“发票代码”时填写，没有就留空字符串，禁止把发票号码复制到发票代码。"
                "line_items 必须是对象数组，元素格式为 {\"name\": 项目名称, \"amount\": 金额}；"
                "OCR 中出现“项目名称/明细/商品服务”等明细时必须逐项输出，禁止返回空数组。"
                "只填写票面明确出现的字段；票面没有小计或税额时保持 null，禁止用总金额反推小计或税额。"
                "field_confidence 必须是对象，键为字段名，值为 0 到 1 之间的小数；"
                "只对票面实际印出的字段给出高置信度，票面未出现的可选字段保持空值并把置信度设为 0，"
                "不要因为字段缺失而给出 0.5 左右的中等置信度。"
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
    if thinking == "enabled":
        options["extra_body"] = {"thinking": {"type": thinking}}
        if settings.llm_reasoning_effort in {"high", "max"}:
            options["reasoning_effort"] = settings.llm_reasoning_effort
        return options
    if thinking == "disabled":
        options["temperature"] = 0.1
        options["extra_body"] = {"thinking": {"type": "disabled"}}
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


def _merge_llm_fields(fallback: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge LLM output without letting empty optional values erase rule fallback data."""

    merged = normalize_fields(fallback)
    for key, raw_value in patch.items():
        if key not in FIELD_KEYS:
            continue
        candidate = normalize_fields({**merged, key: raw_value})[key]
        if key in {"subtotal_amount", "tax_amount", "total_amount"}:
            if candidate is not None:
                merged[key] = candidate
        elif key in {"line_items", "notes"}:
            if candidate:
                merged[key] = candidate
        elif isinstance(candidate, str):
            if candidate:
                merged[key] = candidate
        elif candidate is not None:
            merged[key] = candidate
    return normalize_fields(merged)


def _drop_duplicated_invoice_code(fields: dict[str, Any], field_confidence: dict[str, float]) -> None:
    code = "".join(str(fields.get("invoice_code") or "").split()).upper()
    number = "".join(str(fields.get("invoice_number") or "").split()).upper()
    if code and number and code == number:
        fields["invoice_code"] = ""
        field_confidence.pop("invoice_code", None)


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
            llm_line_items_usable = bool(
                normalize_fields({"line_items": llm_fields.get("line_items")}).get("line_items")
            )
            fields = _merge_llm_fields(fallback, llm_fields)
            _drop_duplicated_invoice_code(fields, field_confidence)
            if not llm_line_items_usable:
                field_confidence.pop("line_items", None)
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
