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
    for doc in documents:
        fields = doc.get("fields", {})
        category = fields.get("category") or "未分类"
        amount = fields.get("total_amount") or 0.0
        category_spend[category] = round(category_spend.get(category, 0.0) + float(amount), 2)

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
        "audit_event_count": len(audit_events),
        "funnel": {
            "uploaded": total,
            "extracted": sum(1 for doc in documents if doc.get("processing_stage") in {"extracted", "auto_ready", "needs_human_review", "blocked"}),
            "matched": sum(1 for doc in documents if doc.get("matched_transaction_id")),
            "policy_checked": sum(1 for doc in documents if doc.get("policy_status") != "unchecked"),
            "submitted": len(expense_records),
        },
    }
