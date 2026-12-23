from __future__ import annotations

from typing import Any


def build_dashboard(
    documents: list[dict[str, Any]],
    expense_records: list[dict[str, Any]],
    audit_events: list[dict[str, Any]],
    agent_document_ids: set[str] | None = None,
) -> dict[str, Any]:
    total = len(documents)
    agent_ids = agent_document_ids or set()
    submitted_or_ready = sum(
        1
        for doc in documents
        if doc.get("status") == "submitted" or doc.get("processing_stage") == "auto_ready"
    )
    blocked = sum(
        1
        for doc in documents
        if doc.get("policy_status") == "blocked" or doc.get("processing_stage") == "blocked"
    )
    needs_review = sum(
        1 for doc in documents if doc.get("processing_stage") == "needs_human_review"
    )
    auto_ready = sum(1 for doc in documents if doc.get("processing_stage") == "auto_ready")
    agent_handled_count = sum(1 for doc in documents if doc.get("id") in agent_ids)
    agent_success_count = sum(
        1
        for doc in documents
        if doc.get("id") in agent_ids
        and (doc.get("status") == "submitted" or doc.get("processing_stage") == "auto_ready")
    )

    category_spend: dict[str, float] = {}
    risk_distribution = {"low": 0, "medium": 0, "high": 0}
    risk_check_counts: dict[str, dict[str, Any]] = {}
    clause_counts: dict[str, int] = {}
    risk_intercepted = 0
    for doc in documents:
        fields = doc.get("fields", {})
        category = fields.get("category") or "未分类"
        amount = fields.get("total_amount") or 0.0
        category_spend[category] = round(category_spend.get(category, 0.0) + float(amount), 2)
        risk = doc.get("risk_result") or {}
        score = int(doc.get("risk_score") or risk.get("risk_score") or 0)
        threshold = int(risk.get("threshold") or 70)
        level = risk.get("risk_level") or ("high" if score >= threshold else "medium" if score >= 40 else "low")
        if level not in risk_distribution:
            level = "high" if score >= 70 else "medium" if score >= 40 else "low"
        risk_distribution[level] += 1
        if risk.get("blocking_findings") or (risk.get("requires_review") and score >= threshold):
            risk_intercepted += 1
        for check in risk.get("triggered_checks") or []:
            key = str(check.get("key") or "")
            if not key:
                continue
            entry = risk_check_counts.setdefault(key, {"key": key, "title": check.get("title") or key, "count": 0})
            entry["count"] += 1
        policy_result = doc.get("policy_result") or {}
        for rule in policy_result.get("matched_rules") or []:
            clause = str(rule.get("clause_ref") or "").strip()
            if clause:
                clause_counts[clause] = clause_counts.get(clause, 0) + 1

    return {
        "total_documents": total,
        "submitted_count": len(expense_records),
        "auto_ready_count": auto_ready,
        "needs_review_count": needs_review,
        "blocked_count": blocked,
        "automation_rate": round(submitted_or_ready / total, 2) if total else 0.0,
        "agent_handled_count": agent_handled_count,
        "agent_success_count": agent_success_count,
        "agent_success_rate": round(agent_success_count / agent_handled_count, 2)
        if agent_handled_count
        else None,
        "estimated_minutes_saved": total * 4,
        "category_spend": category_spend,
        "risk_distribution": risk_distribution,
        "risk_intercepted_count": risk_intercepted,
        "risk_triggered_checks": sorted(risk_check_counts.values(), key=lambda item: (-item["count"], item["key"])),
        "policy_clause_hits": [
            {"clause_ref": clause, "count": count}
            for clause, count in sorted(clause_counts.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
        "audit_event_count": len(audit_events),
        "funnel": {
            "uploaded": total,
            "extracted": sum(1 for doc in documents if doc.get("processing_stage") in {"extracted", "auto_ready", "needs_human_review", "blocked"}),
            "matched": sum(1 for doc in documents if doc.get("matched_transaction_id")),
            "policy_checked": sum(1 for doc in documents if doc.get("policy_status") != "unchecked"),
            "submitted": len(expense_records),
        },
    }
