from __future__ import annotations

from typing import Any

from .policy_service import evaluate_with_default_policy
from .schemas import normalize_fields


DEFAULT_AMOUNT_LIMIT = 2000.0
CATEGORY_LIMITS = {
    "餐饮": 300.0,
    "交通出行": 800.0,
    "办公/云服务": 1500.0,
}
REIMBURSEMENT_MODES = {"unset", "corporate", "personal"}


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def normalize_reimbursement_mode(mode: str | None) -> str:
    value = str(mode or "unset").strip().lower()
    return value if value in REIMBURSEMENT_MODES else "unset"


def normalize_reimbursement_info(info: dict[str, Any] | None) -> dict[str, str]:
    data = info or {}
    return {
        "reimburser_name": str(data.get("reimburser_name") or "").strip(),
        "payee_account": str(data.get("payee_account") or "").strip(),
        "payee_bank": str(data.get("payee_bank") or "").strip(),
    }


def reimbursement_info_complete(info: dict[str, Any] | None) -> bool:
    data = normalize_reimbursement_info(info)
    return all(data.values())


def _normalise_approved_exceptions(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    approved: list[dict[str, Any]] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        rule = str(item.get("rule") or "").strip()
        reason = str(item.get("reason") or "").strip()
        blockers = [str(blocker) for blocker in item.get("blockers") or [] if str(blocker).strip()]
        if not rule:
            continue
        approved.append({"rule": rule, "reason": reason, "blockers": blockers})
    return approved


def _exception_covers_blocker(blocker: str, exception: dict[str, Any]) -> bool:
    rule = str(exception.get("rule") or "")
    if rule in {"amount_limit", "single_amount_limit"} and blocker.startswith("单笔金额超过"):
        return True
    if rule == "single_amount_limit" and any(
        str(item.get("rule_key") or "") == "single_amount_limit"
        and str(item.get("detail") or "") == blocker
        for item in exception.get("matched_rules") or []
    ):
        return True
    return blocker in (exception.get("blockers") or [])


def apply_approved_policy_exceptions(
    policy_result: dict[str, Any],
    approved_exceptions: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    approved = _normalise_approved_exceptions(approved_exceptions)
    if not approved:
        return policy_result

    result = dict(policy_result)
    blockers = [str(item) for item in result.get("blockers") or []]
    warnings = [str(item) for item in result.get("warnings") or []]
    explanations = [str(item) for item in result.get("explanations") or []]
    matched_rules = [dict(item) for item in result.get("matched_rules") or []]
    remaining_blockers: list[str] = []
    waived_blockers: list[str] = []

    for blocker in blockers:
        covering = next((exception for exception in approved if _exception_covers_blocker(blocker, exception)), None)
        if covering:
            waived_blockers.append(blocker)
            for item in matched_rules:
                if str(item.get("detail") or "") == blocker and not item.get("waived"):
                    item["waived"] = True
                    item["waived_reason"] = covering.get("reason") or ""
        else:
            remaining_blockers.append(blocker)

    for blocker in waived_blockers:
        warnings.append(f"人工例外已放行：{blocker}")
    for exception in approved:
        if exception.get("reason"):
            explanations.append(f"例外说明：{exception['reason']}")

    result["blockers"] = _dedupe(remaining_blockers)
    result["warnings"] = _dedupe(warnings)
    result["explanations"] = _dedupe(explanations)
    if matched_rules:
        result["matched_rules"] = matched_rules
    result["approved_exceptions"] = approved
    if result["blockers"]:
        result["status"] = "blocked"
    elif result["warnings"]:
        result["status"] = "warning"
    else:
        result["status"] = "pass"
    return result


def approve_policy_exception(policy_result: dict[str, Any], reason: str) -> dict[str, Any]:
    result = dict(policy_result)
    clean_reason = reason.strip() or "未填写例外原因"
    explanations = [str(item) for item in result.get("explanations") or []]
    explanations.append(f"例外说明：{clean_reason}")
    result["explanations"] = _dedupe(explanations)
    result.setdefault("warnings", [])
    result.setdefault("blockers", [])

    amount_blockers = [
        str(blocker)
        for blocker in result.get("blockers") or []
        if str(blocker).startswith("单笔金额超过")
    ]
    approved = _normalise_approved_exceptions(result.get("approved_exceptions") or [])
    if amount_blockers:
        approved.append({"rule": "amount_limit", "reason": clean_reason, "blockers": amount_blockers})
        return apply_approved_policy_exceptions(result, approved)

    if not result.get("status") or result.get("status") == "unchecked":
        warnings = [str(item) for item in result.get("warnings") or []]
        warnings.append("人工补充了政策例外说明，等待重新校验")
        result["warnings"] = _dedupe(warnings)
        result["status"] = "warning"
    return result


def evaluate_policy(
    fields: dict[str, Any],
    validation: dict[str, Any],
    *,
    duplicate_of: str | None = None,
    match_result: dict[str, Any] | None = None,
    field_confidence: dict[str, float] | None = None,
    approved_exceptions: list[dict[str, Any]] | None = None,
    reimbursement_mode: str = "unset",
    reimbursement_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = evaluate_with_default_policy(
        fields,
        validation,
        duplicate_of=duplicate_of,
        match_result=match_result,
        field_confidence=field_confidence,
        reimbursement_mode=reimbursement_mode,
        reimbursement_info=reimbursement_info,
    )
    result["reimbursement_mode"] = normalize_reimbursement_mode(reimbursement_mode)
    result["reimbursement_info_complete"] = reimbursement_info_complete(
        normalize_reimbursement_info(reimbursement_info)
    )
    return apply_approved_policy_exceptions(result, approved_exceptions)


def build_action_plan(document: dict[str, Any]) -> list[str]:
    mode = normalize_reimbursement_mode(document.get("reimbursement_mode"))
    plan = [
        "打开隔离浏览器中的报销表单",
        "逐项填写票据结构化字段",
        "提交前保留人工可见的字段快照",
        "提交后截图并写入审计时间线",
    ]
    if mode == "corporate":
        plan.insert(1, "按企业卡核销模式提交，并关联企业卡交易流水")
    elif mode == "personal":
        plan.insert(1, "按个人垫付报销模式提交，并带上报销人与收款信息")
    if document.get("matched_transaction_id"):
        plan.insert(1, "附带已匹配企业卡交易编号")
    return plan
