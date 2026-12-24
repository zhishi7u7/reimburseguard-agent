from __future__ import annotations

from typing import Any

from .clock import business_today
from .finance import convert_fields_for_policy
from .intelligence import requires_line_item_review
from .policy_engine import evaluate_policy_rules, load_default_policy
from .risk import evaluate_risk, load_company_profile
from .schemas import normalize_fields


LEGACY_RULE_LABELS = [
    "重复票据拦截",
    "金额上限校验",
    "类别阈值提醒",
    "企业卡交易匹配",
    "报销模式校验",
    "关键字段置信度分流",
]
REIMBURSEMENT_MODES = {"unset", "corporate", "personal"}


def _normalize_mode(mode: str | None) -> str:
    value = str(mode or "unset").strip().lower()
    return value if value in REIMBURSEMENT_MODES else "unset"


def _normalize_reimbursement_info(info: dict[str, Any] | None) -> dict[str, str]:
    data = info or {}
    return {
        "reimburser_name": str(data.get("reimburser_name") or "").strip(),
        "payee_account": str(data.get("payee_account") or "").strip(),
        "payee_bank": str(data.get("payee_bank") or "").strip(),
    }


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def _compose_status(result: dict[str, Any]) -> dict[str, Any]:
    if result.get("blockers"):
        result["status"] = "blocked"
    elif result.get("warnings") or result.get("required_approvals"):
        result["status"] = "warning"
    else:
        result["status"] = "pass"
    return result


def combine_compatibility_checks(
    result: dict[str, Any],
    fields: dict[str, Any],
    validation: dict[str, Any] | None,
    *,
    duplicate_of: str | None = None,
    match_result: dict[str, Any] | None = None,
    field_confidence: dict[str, float] | None = None,
    reimbursement_mode: str = "unset",
    reimbursement_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Overlay legacy deterministic checks so existing callers keep behavior."""

    data = normalize_fields(fields)
    mode = _normalize_mode(reimbursement_mode)
    info = _normalize_reimbursement_info(reimbursement_info)
    info_complete = all(info.values())
    blockers = list(result.get("blockers") or [])
    warnings = list(result.get("warnings") or [])
    explanations = list(result.get("explanations") or [])

    validation = validation or {}
    for error in validation.get("errors") or []:
        blockers.append(str(error))
    for warning in validation.get("warnings") or []:
        warnings.append(str(warning))

    if duplicate_of:
        blockers.append("疑似重复报销")
        explanations.append(f"当前票据与历史记录 {duplicate_of} 命中重复规则")

    matched = bool(match_result and match_result.get("matched"))
    if mode == "corporate":
        if matched:
            explanations.append("企业卡核销：已按商户、日期、金额匹配企业卡交易")
        else:
            blockers.append("企业卡核销需匹配到企业卡交易记录")
    elif mode == "personal":
        explanations.append("个人垫付：无需匹配企业卡交易")
        if not info_complete:
            blockers.append("个人垫付需填写报销人与收款账户信息")
    elif match_result and not matched:
        warnings.append("未匹配企业卡交易")
    elif matched:
        explanations.append("已按商户、日期、金额匹配企业卡交易")

    confidence = field_confidence or {}
    critical_low = [
        key
        for key in ("seller_name", "issue_date", "total_amount", "category")
        if confidence.get(key, 1.0) < 0.6
    ]
    if critical_low:
        warnings.append("关键字段置信度偏低，需要人工复核")
    if requires_line_item_review(data) and confidence.get("line_items", 1.0) < 0.6:
        warnings.append("明细项目置信度偏低，需要人工复核")

    result["blockers"] = _dedupe(blockers)
    result["warnings"] = _dedupe(warnings)
    result["explanations"] = _dedupe(explanations)
    result["rules"] = list(LEGACY_RULE_LABELS)
    result["reimbursement_mode"] = mode
    result["reimbursement_info_complete"] = info_complete
    return _compose_status(result)


def evaluate_with_default_policy(
    fields: dict[str, Any],
    validation: dict[str, Any] | None = None,
    *,
    duplicate_of: str | None = None,
    match_result: dict[str, Any] | None = None,
    field_confidence: dict[str, float] | None = None,
    reimbursement_mode: str = "unset",
    reimbursement_info: dict[str, Any] | None = None,
    evaluation_date: str | None = None,
) -> dict[str, Any]:
    """Compatibility entry point used by ``policy.evaluate_policy``.

    It evaluates the YAML default policy through the same rule engine while
    additionally applying legacy validation/reimbursement/confidence checks.
    """

    policy = load_default_policy()
    context: dict[str, Any] = {
        "evaluation_date": evaluation_date,
        "reimbursement_mode": reimbursement_mode,
        "duplicate_of": duplicate_of,
    }
    engine_result = evaluate_policy_rules(policy, fields, context)
    return combine_compatibility_checks(
        engine_result,
        fields,
        validation,
        duplicate_of=duplicate_of,
        match_result=match_result,
        field_confidence=field_confidence,
        reimbursement_mode=reimbursement_mode,
        reimbursement_info=reimbursement_info,
    )


def _risk_blocker_messages(risk_result: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    for check in risk_result.get("blocking_findings") or []:
        key = str(check.get("key") or "")
        if key.startswith("duplicate_"):
            messages.append("疑似重复报销")
        elif key == "low_confidence_or_missing_fields":
            continue
        else:
            messages.append(str(check.get("message") or check.get("title") or key))
    return _dedupe(messages)


def evaluate_document_policy(
    storage: Any,
    policy_store: Any,
    document: dict[str, Any],
) -> dict[str, Any]:
    """Full risk + policy evaluation used by the live application."""

    fields = normalize_fields(document.get("fields") or {})
    validation = document.get("validation") or {}
    policy = policy_store.get_active_policy()
    existing_documents = storage.list_documents()
    human_edits = list(document.get("human_edits") or [])
    low_fields = [
        key
        for key, value in (document.get("field_confidence") or {}).items()
        if float(value or 0.0) < 0.6
    ]
    evaluation_date = document.get("evaluation_date") or business_today().isoformat()
    ignored = bool(document.get("duplicate_waived"))
    risk_context = {
        "employee_id": document.get("employee_id") or "",
        "department": document.get("department") or "",
        "cost_center": document.get("cost_center") or "",
        "project_code": document.get("project_code") or "",
    }
    risk_result = evaluate_risk(
        fields,
        existing_documents,
        document_id=document.get("id"),
        file_sha256=document.get("file_sha256") or "",
        human_edits=human_edits,
        low_confidence_fields=document.get("low_confidence_fields") or low_fields,
        field_confidence=document.get("field_confidence") or {},
        evaluation_date=evaluation_date,
        policy=policy,
        company_profile=load_company_profile(),
        ignore_duplicates=ignored,
        employee_id=document.get("employee_id") or None,
        context=risk_context,
        invoice_verification=document.get("verification") or None,
    )
    duplicate_of = None if ignored else (risk_result.get("duplicate_of") or document.get("duplicate_of"))
    risk_result["duplicate_of"] = duplicate_of
    context: dict[str, Any] = {
        "evaluation_date": evaluation_date,
        "duplicate_of": duplicate_of,
        "risk_result": risk_result,
        "reimbursement_mode": document.get("reimbursement_mode") or "unset",
        "grade": document.get("employee_grade") or document.get("grade") or "",
        "city_tier": document.get("city_tier"),
        "employee_id": document.get("employee_id") or "",
        "nights": document.get("nights"),
        "days": document.get("days"),
        "person_count": document.get("person_count"),
        "total_reimbursement_amount": document.get("total_reimbursement_amount"),
    }
    policy_fields, fx_conversion = convert_fields_for_policy(fields)
    engine_result = evaluate_policy_rules(policy, policy_fields, context)
    result = combine_compatibility_checks(
        engine_result,
        fields,
        validation,
        duplicate_of=duplicate_of,
        match_result=document.get("match_result") or None,
        field_confidence=document.get("field_confidence") or {},
        reimbursement_mode=document.get("reimbursement_mode") or "unset",
        reimbursement_info=document.get("reimbursement_info") or {},
    )
    blockers = list(result.get("blockers") or [])
    for message in _risk_blocker_messages(risk_result):
        if message not in blockers:
            blockers.append(message)
    result["blockers"] = _dedupe(blockers)
    result["risk_result"] = risk_result
    result["risk_score"] = risk_result["risk_score"]
    result["risk_level"] = risk_result["risk_level"]
    result["duplicate_of"] = duplicate_of
    result["fx_conversion"] = fx_conversion
    result["target_employee_id"] = document.get("employee_id") or ""
    result["document_id"] = document.get("id")
    return _compose_status(result)


def evaluate_risk_only(
    fields: dict[str, Any],
    existing_documents: list[dict[str, Any]] | None = None,
    *,
    document: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    doc = document or {}
    risk = evaluate_risk(
        fields,
        existing_documents,
        document_id=doc.get("id"),
        file_sha256=doc.get("file_sha256") or "",
        human_edits=list(doc.get("human_edits") or []),
        low_confidence_fields=doc.get("low_confidence_fields") or [],
        field_confidence=doc.get("field_confidence") or {},
        evaluation_date=doc.get("evaluation_date") or business_today().isoformat(),
        policy=policy,
        ignore_duplicates=bool(doc.get("duplicate_waived")),
        employee_id=doc.get("employee_id") or None,
    )
    return risk
