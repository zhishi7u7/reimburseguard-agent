from __future__ import annotations

import re
from typing import Any

from .schemas import normalize_fields, parse_number


STANDARD_FIELD_LABELS = {
    "document_type": "票据类型",
    "seller_name": "销售方/商户",
    "invoice_code": "发票代码",
    "invoice_number": "发票号码",
    "issue_date": "开票/消费日期",
    "buyer_name": "购买方",
    "buyer_tax_id": "购买方税号",
    "subtotal_amount": "金额",
    "tax_amount": "税额",
    "total_amount": "总金额",
    "category": "消费类别",
    "payment_method": "支付方式",
    "line_items": "明细项目",
}

CRITICAL_FIELDS = ("seller_name", "issue_date", "total_amount", "category")
DETAIL_REQUIRED_MARKERS = ("发票", "行程单", "电子凭证")


def build_field_intelligence(
    fields: dict[str, Any],
    ocr_text: str = "",
    source: str = "rules",
    llm_field_confidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = normalize_fields(fields)
    base_confidence = max(0.0, min(float(data.get("confidence") or 0.0), 1.0))
    llm_scores = _normalize_confidence_map(llm_field_confidence)
    arithmetic_consistency = _amounts_are_consistent(data)

    field_confidence: dict[str, float] = {}
    field_sources: dict[str, str] = {}
    low_confidence_fields: list[str] = []
    for key in STANDARD_FIELD_LABELS:
        value = data.get(key)
        present = _is_present(value)
        llm_score = llm_scores.get(key)

        if not present:
            if key in {"subtotal_amount", "tax_amount"} and data["document_type"] == "小票":
                score = 0.62
            elif llm_score is not None:
                score = min(0.55, llm_score * 0.75)
            else:
                score = 0.22
        else:
            ocr_signal = _ocr_signal(key, value, ocr_text)
            format_signal = _format_signal(key, value, data)
            arithmetic_signal = _arithmetic_signal(key, value, arithmetic_consistency)
            if llm_score is not None:
                score = (
                    0.52 * llm_score
                    + 0.2 * ocr_signal
                    + 0.18 * format_signal
                    + 0.1 * arithmetic_signal
                )
            else:
                heuristic_score = max(base_confidence, 0.64 if source == "rules" else 0.72)
                score = (
                    0.35 * heuristic_score
                    + 0.25 * ocr_signal
                    + 0.25 * format_signal
                    + 0.15 * arithmetic_signal
                )
        score = round(score, 2)
        field_confidence[key] = score
        field_sources[key] = source if present else "missing"
        if score < 0.6:
            low_confidence_fields.append(key)

    return {
        "field_confidence": field_confidence,
        "field_sources": field_sources,
        "standard_mapping": STANDARD_FIELD_LABELS,
        "low_confidence_fields": low_confidence_fields,
        "extraction_source": source,
    }


def _normalize_confidence_map(value: dict[str, Any] | None) -> dict[str, float]:
    if not isinstance(value, dict):
        return {}
    normalized: dict[str, float] = {}
    for key, raw_score in value.items():
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            continue
        normalized[str(key)] = max(0.0, min(score, 1.0))
    return normalized


def _is_present(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value)
    return value is not None and str(value).strip() != ""


def _compact(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def _ocr_signal(key: str, value: Any, ocr_text: str) -> float:
    compact_ocr = _compact(ocr_text)
    if not compact_ocr:
        return 0.45
    if key in {"subtotal_amount", "tax_amount", "total_amount"}:
        number = parse_number(value)
        if number is None:
            return 0.15
        candidates = {
            f"{number:.2f}",
            f"{number:g}",
            f"￥{number:.2f}",
            f"¥{number:.2f}",
        }
        return 1.0 if any(_compact(candidate) in compact_ocr for candidate in candidates) else 0.35
    if key == "issue_date":
        raw = str(value or "")
        if not raw:
            return 0.15
        variants = {raw, raw.replace("-", ""), raw.replace("-", "年", 1).replace("-", "月") + "日"}
        return 1.0 if any(_compact(item) in compact_ocr for item in variants) else 0.35
    if key == "line_items":
        items = value if isinstance(value, list) else []
        if not items:
            return 0.15
        hits = 0
        for item in items:
            name = item.get("name") if isinstance(item, dict) else str(item)
            if name and _compact(name) in compact_ocr:
                hits += 1
        return hits / max(len(items), 1) if hits else 0.35
    text = _compact(value)
    if not text:
        return 0.15
    if text in compact_ocr:
        return 1.0
    if len(text) >= 4 and any(part and part in compact_ocr for part in re.split(r"[/,，、\s]+", str(value))):
        return 0.72
    return 0.35


def _format_signal(key: str, value: Any, data: dict[str, Any]) -> float:
    if key in {"subtotal_amount", "tax_amount", "total_amount"}:
        number = parse_number(value)
        return 1.0 if number is not None and number >= 0 else 0.2
    if key == "issue_date":
        return 1.0 if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value or "")) else 0.25
    if key in {"invoice_code", "invoice_number"}:
        text = str(value or "").strip()
        if not text:
            return 0.15
        return 1.0 if re.fullmatch(r"[A-Za-z0-9\-]{6,24}", text) else 0.68
    if key == "buyer_tax_id":
        text = str(value or "").strip()
        if not text:
            return 0.15
        return 1.0 if re.fullmatch(r"[A-Z0-9]{8,24}", text) else 0.58
    if key == "line_items":
        return 0.9 if isinstance(value, list) and value else 0.2
    if key == "category":
        known_markers = ("餐饮", "交通", "差旅", "住宿", "办公", "云服务", "其他")
        return 1.0 if any(marker in str(value) for marker in known_markers) else 0.72
    if key == "document_type":
        return 1.0 if str(value or "") in {"发票", "小票", "收据", "电子凭证", "未知"} else 0.72
    if key == "payment_method":
        return 0.9 if str(value or "").strip() else 0.2
    return 0.9 if str(value or "").strip() else 0.2


def _amounts_are_consistent(data: dict[str, Any]) -> bool | None:
    subtotal = parse_number(data.get("subtotal_amount"))
    tax = parse_number(data.get("tax_amount"))
    total = parse_number(data.get("total_amount"))
    if subtotal is None or tax is None or total is None:
        return None
    return abs((subtotal + tax) - total) <= 0.02


def _arithmetic_signal(key: str, value: Any, consistent: bool | None) -> float:
    if key not in {"subtotal_amount", "tax_amount", "total_amount"}:
        return 0.55
    if parse_number(value) is None:
        return 0.15
    if consistent is True:
        return 1.0
    if consistent is False:
        return 0.18
    return 0.65


def requires_line_item_review(fields: dict[str, Any]) -> bool:
    data = normalize_fields(fields)
    document_type = str(data.get("document_type") or "")
    return any(marker in document_type for marker in DETAIL_REQUIRED_MARKERS)


def low_fields_requiring_review(fields: dict[str, Any], intelligence: dict[str, Any]) -> set[str]:
    low_fields = set(intelligence.get("low_confidence_fields", []))
    review_fields = set(CRITICAL_FIELDS)
    if requires_line_item_review(fields):
        review_fields.add("line_items")
    return low_fields.intersection(review_fields)


def decide_processing_stage(
    fields: dict[str, Any],
    intelligence: dict[str, Any],
    policy_result: dict[str, Any] | None = None,
) -> str:
    policy_status = (policy_result or {}).get("status", "unchecked")
    if policy_status == "blocked":
        return "blocked"

    data = normalize_fields(fields)
    review_low = low_fields_requiring_review(data, intelligence)
    if review_low or data.get("confidence", 0.0) < 0.60:
        return "needs_human_review"

    if policy_status == "pass":
        return "auto_ready"
    if policy_status == "warning":
        return "needs_human_review"
    return "extracted"
