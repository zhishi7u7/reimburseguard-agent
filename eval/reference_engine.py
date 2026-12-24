from __future__ import annotations

"""Reference implementation of a traditional hardcoded expense-checking approach.

Used only by ``python -m eval.run --engine reference`` to produce a comparison
column. It intentionally models the limitations of traditional hardcoded
approaches: fixed thresholds, raw invoice-number equality, and no
fingerprint/split/header/human-edit risk checks.
"""

from typing import Any

from app.matching import score_transaction_match
from app.schemas import normalize_fields
from app.validation import validate_invoice_fields


DEFAULT_AMOUNT_LIMIT = 2000.0
CATEGORY_LIMITS = {"餐饮": 300.0, "交通出行": 800.0, "办公/云服务": 1500.0}


def _reference_duplicate(fields: dict[str, Any], file_sha256: str, existing_documents: list[dict[str, Any]]) -> tuple[str | None, str]:
    invoice_number = str(fields.get("invoice_number") or "").strip()
    sha = str(file_sha256 or "").strip()
    for document in existing_documents:
        other_fields = document.get("fields") or document
        if invoice_number and invoice_number == str(other_fields.get("invoice_number") or "").strip():
            return str(document.get("id")), "invoice"
        if sha and sha == str(document.get("file_sha256") or "").strip():
            return str(document.get("id")), "sha"
    return None, ""


def evaluate_reference_policy(
    fields: dict[str, Any],
    validation: dict[str, Any],
    *,
    duplicate_of: str | None = None,
    match_result: dict[str, Any] | None = None,
    field_confidence: dict[str, float] | None = None,
    reimbursement_mode: str = "unset",
    reimbursement_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = normalize_fields(fields)
    blockers: list[str] = []
    warnings: list[str] = list(validation.get("warnings") or [])
    explanations: list[str] = []
    for error in validation.get("errors") or []:
        blockers.append(str(error))
    if duplicate_of:
        blockers.append("疑似重复报销")
        explanations.append(f"当前票据与历史记录 {duplicate_of} 命中重复规则")
    total = data.get("total_amount") or 0.0
    if total > DEFAULT_AMOUNT_LIMIT:
        blockers.append(f"单笔金额超过 {DEFAULT_AMOUNT_LIMIT:.2f} 元")
    category_limit = CATEGORY_LIMITS.get(data.get("category") or "")
    if category_limit is not None and total > category_limit:
        warnings.append(f"{data['category']} 类金额超过建议阈值 {category_limit:.2f} 元")

    mode = str(reimbursement_mode or "unset")
    matched = bool(match_result and match_result.get("matched"))
    if mode == "corporate":
        if matched:
            explanations.append("企业卡核销：已按商户、日期、金额匹配企业卡交易")
        else:
            blockers.append("企业卡核销需匹配到企业卡交易记录")
    elif mode == "personal":
        explanations.append("个人垫付：无需匹配企业卡交易")
        info = reimbursement_info or {}
        if not all(str(info.get(key) or "").strip() for key in ("reimburser_name", "payee_account", "payee_bank")):
            blockers.append("个人垫付需填写报销人与收款账户信息")
    elif match_result and not matched:
        warnings.append("未匹配企业卡交易")
    elif matched:
        explanations.append("已按商户、日期、金额匹配企业卡交易")

    confidence = field_confidence or {}
    critical_low = [
        key for key in ("seller_name", "issue_date", "total_amount", "category")
        if confidence.get(key, 1.0) < 0.6
    ]
    if critical_low:
        warnings.append("关键字段置信度偏低，需要人工复核")
    if "发票" in str(data.get("document_type") or "") and confidence.get("line_items", 1.0) < 0.6:
        warnings.append("明细项目置信度偏低，需要人工复核")
    status = "blocked" if blockers else "warning" if warnings else "pass"
    return {
        "status": status,
        "blockers": list(dict.fromkeys(blockers)),
        "warnings": list(dict.fromkeys(warnings)),
        "explanations": list(dict.fromkeys(explanations)),
    }


def evaluate_reference_case(
    case: dict[str, Any],
    extracted_fields: dict[str, Any],
    file_sha256: str,
    field_confidence: dict[str, float] | None = None,
) -> dict[str, Any]:
    context = case.get("context") or {}
    fields = normalize_fields({**extracted_fields, **(context.get("human_edits") or {})})
    validation = validate_invoice_fields(fields)
    existing = context.get("existing_documents") or []
    duplicate_of, duplicate_kind = _reference_duplicate(fields, file_sha256, existing)
    if duplicate_of:
        validation["warnings"].append(f"疑似重复票据，已存在记录 {duplicate_of}")
    transactions = context.get("transactions") or []
    match_result = score_transaction_match(fields, transactions) if transactions else {"matched": False, "score": 0.0, "reasons": ["无交易"]}
    mode = str(case.get("mode") or "unset")
    if case.get("employee"):
        # Traditional flow auto-inferred mode from matching; evaluation cases declare
        # the mode their flow uses. Keep the same policy implications.
        pass
    result = evaluate_reference_policy(
        fields,
        validation,
        duplicate_of=duplicate_of,
        match_result=match_result,
        field_confidence=field_confidence or {},
        reimbursement_mode=mode,
        reimbursement_info=context.get("reimbursement_info") or {},
    )
    decision = "blocked" if result["status"] == "blocked" else "review" if result["status"] == "warning" else "pass"
    hit_keys: list[str] = []
    if duplicate_of and duplicate_kind == "invoice":
        hit_keys.append("duplicate_invoice_number")
    elif duplicate_of and duplicate_kind == "sha":
        hit_keys.append("duplicate_file_sha256")
    if result["status"] == "blocked" and any(str(b).startswith("单笔金额超过") for b in result["blockers"]):
        hit_keys.append("single_amount_limit")
    if any("发票号码缺失" in str(w) for w in validation.get("warnings") or []):
        hit_keys.append("invoice_number_missing")
    return {
        "decision": decision,
        "policy": result,
        "risk_score": 0,
        "duplicate_of": duplicate_of,
        "hit_keys": hit_keys,
        "human_edits": [],
        "validation": validation,
    }
