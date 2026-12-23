from __future__ import annotations

import math
import re
from typing import Any

from .schemas import normalize_fields


def validate_invoice_fields(fields: dict[str, Any]) -> dict[str, Any]:
    data = normalize_fields(fields)
    errors: list[str] = []
    warnings: list[str] = []

    if not data["seller_name"]:
        errors.append("销售方/商户名称缺失")
    if data["document_type"] == "发票" and not data["invoice_number"]:
        warnings.append("发票号码缺失")
    if data["issue_date"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["issue_date"]):
        errors.append("日期格式需为 YYYY-MM-DD")
    if not data["category"]:
        warnings.append("消费类别缺失")
    if data["total_amount"] is None:
        errors.append("价税合计/总金额缺失")

    subtotal = data["subtotal_amount"]
    tax = data["tax_amount"]
    total = data["total_amount"]
    if subtotal is not None and tax is not None and total is not None:
        if not math.isclose(round(subtotal + tax, 2), round(total, 2), abs_tol=0.02):
            errors.append("金额与税额之和不等于价税合计")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def detect_duplicate(
    current: dict[str, Any], existing_documents: list[dict[str, Any]]
) -> str | None:
    invoice_number = str(current.get("invoice_number") or "").strip()
    file_sha256 = str(current.get("file_sha256") or "").strip()
    for document in existing_documents:
        if invoice_number and invoice_number == str(document.get("invoice_number") or "").strip():
            return str(document["id"])
        if file_sha256 and file_sha256 == str(document.get("file_sha256") or "").strip():
            return str(document["id"])
    return None

