from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from datetime import date, timedelta
from typing import Any

from .clock import business_today
from .finance import convert_fields_for_policy
from .policy_engine import evaluate_policy_rules
from .risk import evaluate_risk, load_company_profile
from .schemas import normalize_fields
from .validation import validate_invoice_fields

FIELD_LABELS = {
    "document_type": "票据类型",
    "seller_name": "销售方/商户",
    "invoice_code": "发票代码",
    "invoice_number": "发票号码",
    "issue_date": "开票日期",
    "buyer_name": "购买方",
    "buyer_tax_id": "购买方税号",
    "subtotal_amount": "金额",
    "tax_amount": "税额",
    "total_amount": "总金额",
    "category": "消费类别",
    "currency": "币种",
    "payment_method": "支付方式",
}

AUDIT_EVENT_LABELS = {
    "ocr_completed": "OCR 入队",
    "fields_extracted": "字段抽取",
    "policy_checked": "政策校验",
    "policy_exception_explained": "政策例外说明",
    "policy_escalated_for_review": "转交审批",
    "human_fields_edited": "人工改字段",
    "human_review_requested": "转人工复核",
    "agent_confirmation_recorded": "人工确认提交",
    "agent_confirmation_rejected": "人工驳回提交",
    "automation_submitted": "提交完成",
    "duplicate_confirmed_false_positive": "确认非重复",
    "review_abandoned": "放弃处理",
    "appeal_submitted": "员工申诉",
    "appeal_resolved": "申诉处理",
    "invoice_verified": "发票查验",
    "review_workflow_action": "复核协同",
}


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))).lower()


def filter_documents(
    documents: list[dict[str, Any]],
    *,
    q: str = "",
    status: str = "",
    policy_status: str = "",
    risk_level: str = "",
    employee_id: str = "",
    review_status: str = "",
    date_from: str = "",
    date_to: str = "",
) -> list[dict[str, Any]]:
    keyword = _compact(q)
    result = []
    for doc in documents:
        fields = doc.get("fields") or {}
        risk = doc.get("risk_result") or (doc.get("policy_result") or {}).get("risk_result") or {}
        if keyword:
            haystack = _compact(
                " ".join(
                    [
                        str(doc.get("filename") or ""),
                        str(doc.get("employee_id") or ""),
                        str(doc.get("id") or ""),
                        str(fields.get("seller_name") or ""),
                        str(fields.get("invoice_number") or ""),
                        str(fields.get("category") or ""),
                    ]
                )
            )
            if keyword not in haystack:
                continue
        if status and str(doc.get("status") or "") != status:
            continue
        if policy_status and str(doc.get("policy_status") or "") != policy_status:
            continue
        if employee_id and str(doc.get("employee_id") or "") != employee_id:
            continue
        if review_status and str(doc.get("review_status") or "open") != review_status:
            continue
        if risk_level:
            level = str(risk.get("risk_level") or "").lower()
            if risk_level == "none":
                if level:
                    continue
            elif level != risk_level:
                continue
        created = str(doc.get("created_at") or "")[:10]
        if date_from and created and created < date_from:
            continue
        if date_to and created and created > date_to:
            continue
        result.append(doc)
    return result


def _doc_row(doc: dict[str, Any]) -> dict[str, Any]:
    fields = doc.get("fields") or {}
    risk = doc.get("risk_result") or (doc.get("policy_result") or {}).get("risk_result") or {}
    policy = doc.get("policy_result") or {}
    return {
        "document_id": doc.get("id") or "",
        "filename": doc.get("filename") or "",
        "created_at": doc.get("created_at") or "",
        "employee_id": doc.get("employee_id") or "",
        "seller_name": fields.get("seller_name") or "",
        "invoice_number": fields.get("invoice_number") or "",
        "issue_date": fields.get("issue_date") or "",
        "category": fields.get("category") or "",
        "currency": fields.get("currency") or "CNY",
        "total_amount": fields.get("total_amount"),
        "status": doc.get("status") or "",
        "policy_status": doc.get("policy_status") or "",
        "processing_stage": doc.get("processing_stage") or "",
        "review_status": doc.get("review_status") or "open",
        "assigned_to": doc.get("assigned_to") or "",
        "risk_score": doc.get("risk_score") or risk.get("risk_score") or 0,
        "risk_level": risk.get("risk_level") or "",
        "matched_rules": ",".join(str(item.get("rule_key") or "") for item in policy.get("matched_rules") or []),
        "policy_clause_refs": ",".join(str(item.get("clause_ref") or "") for item in policy.get("matched_rules") or []),
        "policy_version": policy.get("policy_version") or policy.get("version") or "",
        "blockers": "；".join(str(item) for item in policy.get("blockers") or []),
        "warnings": "；".join(str(item) for item in policy.get("warnings") or []),
    }


def documents_to_csv(documents: list[dict[str, Any]]) -> str:
    rows = [_doc_row(doc) for doc in documents]
    buffer = io.StringIO()
    if not rows:
        buffer.write("document_id,filename\n")
        return buffer.getvalue()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def documents_to_xlsx(documents: list[dict[str, Any]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    rows = [_doc_row(doc) for doc in documents]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "票据清单"
    headers = list(rows[0].keys()) if rows else ["document_id", "filename"]
    sheet.append(headers)
    header_fill = PatternFill("solid", fgColor="E8DED2")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    for row in rows:
        sheet.append([row.get(header) for header in headers])
    sheet.freeze_panes = "A2"
    for column_cells in sheet.columns:
        letter = column_cells[0].column_letter
        max_len = max(len(str(cell.value or "")) for cell in column_cells[:80])
        sheet.column_dimensions[letter].width = min(max(max_len + 2, 10), 42)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def filter_audit_events(
    events: list[dict[str, Any]],
    *,
    q: str = "",
    event_type: str = "",
    document_id: str = "",
    date_from: str = "",
    date_to: str = "",
    actor: str = "",
) -> list[dict[str, Any]]:
    keyword = _compact(q)
    result = []
    for event in events:
        if event_type and str(event.get("event_type") or "") != event_type:
            continue
        if document_id and str(event.get("document_id") or "") != document_id:
            continue
        detail = event.get("detail") or {}
        event_actor = str(detail.get("actor") or detail.get("resolved_by") or detail.get("requested_by") or "")
        if actor and actor.lower() not in event_actor.lower():
            continue
        created = str(event.get("created_at") or "")[:10]
        if date_from and created and created < date_from:
            continue
        if date_to and created and created > date_to:
            continue
        if keyword:
            haystack = _compact(
                " ".join(
                    [
                        str(event.get("title") or ""),
                        str(event.get("event_type") or ""),
                        str(event.get("document_id") or ""),
                        str(event.get("document_filename") or ""),
                        json.dumps(detail, ensure_ascii=False),
                    ]
                )
            )
            if keyword not in haystack:
                continue
        result.append(event)
    return result


def audit_events_to_csv(events: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["event_id", "created_at", "document_id", "document_filename", "event_type", "title", "detail_json"])
    for event in events:
        writer.writerow(
            [
                event.get("id") or "",
                event.get("created_at") or "",
                event.get("document_id") or "",
                event.get("document_filename") or "",
                event.get("event_type") or "",
                event.get("title") or "",
                json.dumps(event.get("detail") or {}, ensure_ascii=False),
            ]
        )
    return buffer.getvalue()


def trace_field_in_ocr(document: dict[str, Any], field: str) -> dict[str, Any]:
    field_name = str(field or "").split("+")[0].split("/")[0].strip()
    fields = normalize_fields(document.get("fields") or {})
    value = fields.get(field_name)
    ocr_text = str(document.get("ocr_text") or "")
    label = FIELD_LABELS.get(field_name, field_name or "字段")
    candidates: list[str] = []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        candidates.extend([f"{number:.2f}", f"{number:g}", str(value)])
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and item.get("name"):
                candidates.append(str(item["name"]))
    elif value not in (None, ""):
        candidates.append(str(value))
    compact_ocr = _compact(ocr_text)
    found_text = ""
    for candidate in candidates:
        compact_candidate = _compact(candidate)
        if compact_candidate and compact_candidate in compact_ocr:
            found_text = candidate
            break
    start = -1
    end = -1
    if found_text:
        # Locate on the original text using a whitespace/punctuation tolerant scan.
        needle = _compact(found_text)
        normalized_chars: list[str] = []
        index_map: list[int] = []
        for index, char in enumerate(ocr_text):
            compact_char = _compact(char)
            if compact_char:
                normalized_chars.append(compact_char)
                index_map.append(index)
        joined = "".join(normalized_chars)
        pos = joined.find(needle)
        if pos >= 0:
            start = index_map[pos]
            end = index_map[pos + len(needle) - 1] + 1
    if start < 0:
        snippet = ocr_text[:360]
        return {
            "field": field_name,
            "label": label,
            "value": value,
            "found": False,
            "start": -1,
            "end": -1,
            "snippet": snippet,
            "full_text": ocr_text,
            "message": f"未在 OCR 原文中定位到「{label}」的明确值，请核对原件",
        }
    line_start = max(ocr_text.rfind("\n", 0, start) + 1, 0)
    line_end = ocr_text.find("\n", end)
    if line_end < 0:
        line_end = len(ocr_text)
    snippet_start = max(0, line_start)
    snippet_end = min(len(ocr_text), line_end)
    return {
        "field": field_name,
        "label": label,
        "value": value,
        "matched_text": ocr_text[start:end],
        "found": True,
        "start": start,
        "end": end,
        "snippet": ocr_text[snippet_start:snippet_end],
        "snippet_start": snippet_start,
        "snippet_end": snippet_end,
        "full_text": ocr_text,
        "message": f"已在 OCR 原文定位「{label}」",
    }


def build_precheck(
    storage: Any,
    policy_store: Any,
    fields: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ctx = dict(context or {})
    data = normalize_fields(fields)
    validation = validate_invoice_fields(data)
    evaluation_date = str(ctx.get("evaluation_date") or business_today().isoformat())
    policy = policy_store.get_active_policy()
    existing_documents = storage.list_documents()
    risk = evaluate_risk(
        data,
        existing_documents,
        human_edits=list(ctx.get("human_edits") or []),
        low_confidence_fields=list(ctx.get("low_confidence_fields") or []),
        field_confidence=dict(ctx.get("field_confidence") or {}),
        evaluation_date=evaluation_date,
        policy=policy,
        company_profile=load_company_profile(),
        employee_id=str(ctx.get("employee_id") or "") or None,
        context={
            "employee_id": str(ctx.get("employee_id") or ""),
            "department": str(ctx.get("department") or ""),
            "cost_center": str(ctx.get("cost_center") or ""),
            "project_code": str(ctx.get("project_code") or ""),
        },
        invoice_verification=ctx.get("verification") or None,
    )
    rule_context = {
        "evaluation_date": evaluation_date,
        "duplicate_of": risk.get("duplicate_of"),
        "risk_result": risk,
        "grade": ctx.get("employee_grade") or ctx.get("grade") or "",
        "city_tier": ctx.get("city_tier"),
        "employee_id": ctx.get("employee_id") or "",
        "nights": ctx.get("nights"),
        "days": ctx.get("days"),
        "person_count": ctx.get("person_count"),
        "total_reimbursement_amount": ctx.get("total_reimbursement_amount"),
    }
    policy_fields, fx_conversion = convert_fields_for_policy(data)
    rules = evaluate_policy_rules(policy, policy_fields, rule_context)
    suggestions: list[str] = []
    suggestions.extend(f"校验错误：{item}" for item in validation.get("errors") or [])
    suggestions.extend(f"校验提醒：{item}" for item in validation.get("warnings") or [])
    for check in risk.get("triggered_checks") or []:
        suggestions.append(f"风险提示（{check.get('title')}）：{check.get('message')}")
    suggestions.extend(f"政策拦截：{item}" for item in rules.get("blockers") or [])
    suggestions.extend(f"政策提醒：{item}" for item in rules.get("warnings") or [])
    if not suggestions:
        suggestions.append("预检通过：字段完整，未命中当前风险与政策规则；正式提交前仍需上传票据并经人工确认。")
    status = "blocked" if (rules.get("status") == "blocked" or risk.get("blocking_findings")) else "review" if (rules.get("status") == "warning" or validation.get("warnings") or risk.get("requires_review") or validation.get("errors")) else "pass"
    return {
        "status": status,
        "validation": validation,
        "risk_result": risk,
        "risk_score": risk.get("risk_score"),
        "risk_level": risk.get("risk_level"),
        "policy_result": rules,
        "fx_conversion": fx_conversion,
        "suggestions": suggestions,
        "checked_at": evaluation_date,
    }


def compute_dashboard_trends(storage: Any, days: int = 14) -> list[dict[str, Any]]:
    docs = storage.list_documents()
    events = storage.list_all_audit_events()
    today = business_today()
    day_keys = [(today - timedelta(days=offset)).isoformat() for offset in range(days - 1, -1, -1)]
    buckets = {
        key: {"date": key, "uploads": 0, "blocked": 0, "review": 0, "submitted": 0, "interventions": 0, "audited_events": 0}
        for key in day_keys
    }
    for doc in docs:
        key = str(doc.get("created_at") or "")[:10]
        if key in buckets:
            buckets[key]["uploads"] += 1
            if doc.get("policy_status") == "blocked":
                buckets[key]["blocked"] += 1
            if doc.get("processing_stage") == "needs_human_review" or doc.get("status") == "needs_review":
                buckets[key]["review"] += 1
            if doc.get("status") == "submitted":
                buckets[key]["submitted"] += 1
    for event in events:
        key = str(event.get("created_at") or "")[:10]
        if key not in buckets:
            continue
        buckets[key]["audited_events"] += 1
        if str(event.get("event_type") or "") in {"human_review_requested", "policy_exception_explained", "review_workflow_action", "appeal_resolved", "human_fields_edited"}:
            buckets[key]["interventions"] += 1
    return [buckets[key] for key in day_keys]
