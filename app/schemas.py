from __future__ import annotations

from copy import deepcopy
from typing import Any


DEFAULT_FIELDS: dict[str, Any] = {
    "document_type": "未知",
    "seller_name": "",
    "invoice_code": "",
    "invoice_number": "",
    "issue_date": "",
    "buyer_name": "",
    "buyer_tax_id": "",
    "subtotal_amount": None,
    "tax_amount": None,
    "total_amount": None,
    "category": "",
    "currency": "CNY",
    "payment_method": "",
    "line_items": [],
    "confidence": 0.0,
    "notes": [],
}

FIELD_KEYS = tuple(DEFAULT_FIELDS.keys())


def parse_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    text = str(value).strip().replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return None
    try:
        return round(float(text), 2)
    except ValueError:
        return None


def normalize_line_items(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    if isinstance(value, str):
        return [{"name": value.strip(), "amount": None}] if value.strip() else []
    if not isinstance(value, list):
        return []
    items: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, str):
            name = item.strip()
            if name:
                items.append({"name": name, "amount": None})
            continue
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("item") or "").strip()
        if not name:
            continue
        items.append(
            {
                "name": name,
                "amount": parse_number(item.get("amount")),
                "quantity": item.get("quantity"),
            }
        )
    return items


def normalize_notes(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def normalize_fields(data: dict[str, Any] | None) -> dict[str, Any]:
    fields = deepcopy(DEFAULT_FIELDS)
    if data:
        for key in FIELD_KEYS:
            if key in data:
                fields[key] = data[key]

    for key in ("subtotal_amount", "tax_amount", "total_amount"):
        fields[key] = parse_number(fields.get(key))

    fields["line_items"] = normalize_line_items(fields.get("line_items"))
    fields["notes"] = normalize_notes(fields.get("notes"))

    try:
        confidence = float(fields.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    fields["confidence"] = round(max(0.0, min(confidence, 1.0)), 2)

    for key in (
        "document_type",
        "seller_name",
        "invoice_code",
        "invoice_number",
        "issue_date",
        "buyer_name",
        "buyer_tax_id",
        "category",
        "currency",
        "payment_method",
    ):
        fields[key] = str(fields.get(key) or "").strip()

    document_type = fields["document_type"]
    if "发票" in document_type:
        fields["document_type"] = "发票"
    elif "小票" in document_type:
        fields["document_type"] = "小票"
    elif "收据" in document_type:
        fields["document_type"] = "收据"

    return fields


def merge_fields(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = normalize_fields(base)
    for key, value in patch.items():
        if key in FIELD_KEYS:
            merged[key] = value
    return normalize_fields(merged)


def line_items_to_text(items: Any) -> str:
    normalized = normalize_line_items(items)
    rows: list[str] = []
    for item in normalized:
        amount = item.get("amount")
        if amount is None:
            rows.append(item["name"])
        else:
            rows.append(f"{item['name']} {amount:.2f}")
    return "\n".join(rows)
