from __future__ import annotations

import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from .clock import business_today
from .finance import (
    convert_amount,
    determine_budget_scope,
    load_budgets,
    load_exchange_rates,
    load_suppliers,
)
from .schemas import normalize_fields, parse_number


COMPANY_PROFILE_PATH = Path(__file__).resolve().parent.parent / "config" / "company_profile.yaml"
CRITICAL_FIELDS = ("seller_name", "issue_date", "total_amount", "category")
AMOUNT_FIELDS = {"subtotal_amount", "tax_amount", "total_amount"}
FIELD_LABELS = {
    "document_type": "票据类型",
    "seller_name": "销售方/商户",
    "invoice_code": "发票代码",
    "invoice_number": "发票号码",
    "issue_date": "日期",
    "buyer_name": "购买方",
    "buyer_tax_id": "税号",
    "subtotal_amount": "金额",
    "tax_amount": "税额",
    "total_amount": "总金额",
    "category": "消费类别",
    "payment_method": "支付方式",
    "currency": "币种",
}


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def normalize_invoice_number(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    return re.sub(r"\s+", "", text).upper()


def normalize_seller_name(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    return re.sub(r"[\s·•.,，。()（）\[\]【】\-_/\\]+", "", text)


def normalize_buyer_name(value: Any) -> str:
    return normalize_seller_name(value)


def normalize_tax_id(value: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))).upper()


def normalize_currency(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "CNY"
    return unicodedata.normalize("NFKC", raw).upper()


def load_company_profile(path: Path | None = None) -> dict[str, Any]:
    env_path = os.getenv("COMPANY_PROFILE_PATH", "").strip()
    profile_path = Path(path) if path else (Path(env_path) if env_path else COMPANY_PROFILE_PATH)
    with profile_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    company = raw.get("company") if isinstance(raw, dict) else {}
    company = dict(company or {})
    entities = []
    for item in company.get("entities") or []:
        if isinstance(item, dict) and (item.get("name") or item.get("tax_id")):
            entities.append(
                {
                    "name": normalize_buyer_name(item.get("name")),
                    "tax_id": normalize_tax_id(item.get("tax_id")),
                    "display_name": str(item.get("name") or ""),
                    "display_tax_id": str(item.get("tax_id") or ""),
                }
            )
    if not entities and (company.get("name") or company.get("tax_id")):
        entities.append(
            {
                "name": normalize_buyer_name(company.get("name")),
                "tax_id": normalize_tax_id(company.get("tax_id")),
                "display_name": str(company.get("name") or ""),
                "display_tax_id": str(company.get("tax_id") or ""),
            }
        )
    return {
        "name": str(company.get("name") or ""),
        "tax_id": str(company.get("tax_id") or ""),
        "entities": entities,
        "buyer_mismatch_effect": str(company.get("buyer_mismatch_effect") or "block").lower(),
        "allowed_currencies": [normalize_currency(item) for item in company.get("allowed_currencies") or ["CNY"]],
        "split_window_days": int(company.get("split_window_days") or 3),
        "fingerprint_date_tolerance_days": int(company.get("fingerprint_date_tolerance_days") or 1),
        "duplicate_scan_scope": str(company.get("duplicate_scan_scope") or "all_employees"),
    }


def _document_fields(document: dict[str, Any]) -> dict[str, Any]:
    nested = document.get("fields")
    return nested if isinstance(nested, dict) else document


def _field_value(fields: dict[str, Any], key: str) -> str:
    return str(fields.get(key) or "").replace("\n", " ").strip()


def _evidence(field: str, value: Any, compared_to: Any, rule_key: str, *, expected: Any = None, document_id: str | None = None) -> dict[str, Any]:
    item = {
        "field": field,
        "value": value,
        "compared_to": compared_to,
        "expected": expected,
        "rule_key": rule_key,
    }
    if document_id:
        item["document_id"] = document_id
    return item


def _check(
    key: str,
    title: str,
    *,
    triggered: bool,
    severity: str,
    weight: int,
    message: str,
    evidence: list[dict[str, Any]] | None = None,
    blocking: bool = False,
    passed_message: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "title": title,
        "status": "triggered" if triggered else "passed",
        "severity": severity,
        "weight": weight,
        "score": weight if triggered else 0,
        "blocking": blocking if triggered else False,
        "message": message if triggered else (passed_message or message),
        "evidence": evidence or [],
    }


def extract_category_caps(policy: dict[str, Any] | None) -> dict[str, float]:
    caps: dict[str, float] = {}
    default_limit = 2000.0
    for rule in (policy or {}).get("rules") or []:
        if not rule.get("enabled", True):
            continue
        scope = rule.get("scope") or {}
        condition = rule.get("condition") or {}
        if rule.get("type") == "category_threshold" and scope.get("category"):
            try:
                value = float(condition.get("threshold"))
            except (TypeError, ValueError):
                continue
            cap_key = normalize_seller_name(scope["category"])
            caps[cap_key] = min(caps.get(cap_key, value), value)
        elif rule.get("type") == "amount_limit" and not scope and (condition.get("per") in (None, "transaction")):
            try:
                default_limit = float(condition.get("limit"))
            except (TypeError, ValueError):
                pass
    caps.setdefault("__default__", default_limit)
    return caps


def extract_risk_threshold(policy: dict[str, Any] | None, default: int = 70) -> int:
    thresholds: list[int] = []
    for rule in (policy or {}).get("rules") or []:
        if not rule.get("enabled", True) or rule.get("type") != "risk_threshold":
            continue
        try:
            thresholds.append(int(float((rule.get("condition") or {}).get("threshold"))))
        except (TypeError, ValueError):
            continue
    return min(thresholds) if thresholds else default


def compute_human_edits(
    snapshot: dict[str, Any] | None,
    current: dict[str, Any],
    previous_edits: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Diff human-edited fields against the AI extraction snapshot.

    The diff is recomputed from the immutable snapshot, so reverting a value
    removes that edit from the audit diff instead of accumulating stale rows.
    """

    before = normalize_fields(snapshot or current)
    after = normalize_fields(current)
    edits: list[dict[str, Any]] = []
    for key in FIELD_LABELS:
        old = before.get(key)
        new = after.get(key)
        if key in AMOUNT_FIELDS:
            old_num = parse_number(old)
            new_num = parse_number(new)
            if old_num == new_num:
                continue
            delta = round((new_num or 0.0) - (old_num or 0.0), 2)
            if key == "total_amount" and delta > 0:
                risk_level = "high"
                change_type = "amount_increased"
            elif key == "total_amount" and delta < 0:
                risk_level = "medium"
                change_type = "amount_decreased"
            else:
                risk_level = "medium" if abs(delta) > 0 else "low"
                change_type = "amount_increased" if delta > 0 else "amount_decreased"
        elif key == "line_items":
            if (old or []) == (new or []):
                continue
            old, new = old or [], new or []
            risk_level = "low"
            change_type = "modified"
        else:
            old_text = str(old or "")
            new_text = str(new or "")
            if old_text == new_text:
                continue
            if key in {"invoice_number", "invoice_code", "issue_date", "seller_name", "buyer_name", "buyer_tax_id"}:
                risk_level = "high"
                change_type = "identity_modified"
            else:
                risk_level = "medium" if key in {"total_amount", "category"} else "low"
                change_type = "modified"
        edits.append(
            {
                "field": key,
                "label": FIELD_LABELS.get(key, key),
                "before": old,
                "after": new,
                "delta": delta if key in AMOUNT_FIELDS else None,
                "change_type": change_type,
                "risk_level": risk_level,
            }
        )
    return edits


def evaluate_risk(
    fields: dict[str, Any],
    existing_documents: list[dict[str, Any]] | None = None,
    *,
    document_id: str | None = None,
    file_sha256: str = "",
    human_edits: list[dict[str, Any]] | None = None,
    low_confidence_fields: list[str] | None = None,
    field_confidence: dict[str, float] | None = None,
    evaluation_date: str | date | None = None,
    policy: dict[str, Any] | None = None,
    company_profile: dict[str, Any] | None = None,
    ignore_duplicates: bool = False,
    employee_id: str | None = None,
    context: dict[str, Any] | None = None,
    invoice_verification: dict[str, Any] | None = None,
    exchange_rates: dict[str, Any] | None = None,
    suppliers: dict[str, Any] | None = None,
    budgets: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = normalize_fields(fields)
    profile = company_profile or load_company_profile()
    today = _parse_date(evaluation_date) or business_today()
    checks: list[dict[str, Any]] = []
    flags: dict[str, Any] = {
        "duplicate_invoice_number": False,
        "duplicate_fingerprint": False,
        "duplicate_file_sha256": False,
        "split_invoice_suspected": False,
        "buyer_mismatch": False,
        "future_issue_date": False,
        "non_positive_amount": False,
        "unsupported_currency": False,
        "supplier_blacklisted": False,
        "supplier_watched": False,
        "budget_exceeded": False,
        "team_anomaly": False,
        "invoice_verification_failed": False,
        "fx_rate_missing": False,
    }
    duplicate_of: str | None = None
    amount = parse_number(data.get("total_amount"))
    issue_date = _parse_date(data.get("issue_date"))

    # 1. Basic legality checks.
    future = bool(issue_date and issue_date > today)
    flags["future_issue_date"] = future
    checks.append(
        _check(
            "legal_issue_date",
            "开票日期合法性",
            triggered=future,
            severity="high",
            weight=60,
            blocking=True,
            message=f"开票日期 {issue_date.isoformat() if issue_date else ''} 晚于评估日期 {today.isoformat()}",
            evidence=[_evidence("issue_date", data.get("issue_date"), today.isoformat(), "legal_issue_date", expected=f"≤ {today.isoformat()}")] if future else [],
            passed_message="开票日期不晚于评估日期",
        )
    )
    non_positive = amount is None or amount <= 0
    flags["non_positive_amount"] = non_positive
    checks.append(
        _check(
            "legal_amount",
            "金额合法性",
            triggered=non_positive,
            severity="high",
            weight=65,
            blocking=True,
            message="报销金额必须大于 0" if non_positive else "报销金额大于 0",
            evidence=[_evidence("total_amount", amount, "> 0", "legal_amount")] if non_positive else [],
        )
    )
    currency = normalize_currency(data.get("currency"))
    allowed_currencies = set(profile.get("allowed_currencies") or [])
    bad_currency = bool(currency) and currency not in allowed_currencies
    flags["unsupported_currency"] = bad_currency
    checks.append(
        _check(
            "legal_currency",
            "币种合法性",
            triggered=bad_currency,
            severity="high",
            weight=45,
            blocking=True,
            message=f"币种 {currency} 不在允许范围内" if bad_currency else f"币种 {currency} 合法",
            evidence=[_evidence("currency", currency, sorted(allowed_currencies), "legal_currency", expected="CNY")] if bad_currency else [],
        )
    )

    # 2. Duplicate checks across every historical document, including other employees.
    invoice_number = normalize_invoice_number(data.get("invoice_number"))
    seller_key = normalize_seller_name(data.get("seller_name"))
    normalized_sha = str(file_sha256 or "").strip().lower()
    docs = [
        doc
        for doc in (existing_documents or [])
        if str(doc.get("id") or "") != str(document_id or "")
        and doc.get("status") != "abandoned"
    ]
    duplicate_evidence: dict[str, list[dict[str, Any]]] = {
        "invoice": [],
        "sha": [],
        "fingerprint": [],
    }
    if not ignore_duplicates:
        for doc in docs:
            other_fields = _document_fields(doc)
            other_id = str(doc.get("id") or "")
            other_invoice_raw = other_fields.get("invoice_number")
            other_invoice = normalize_invoice_number(other_invoice_raw)
            other_sha = str(doc.get("file_sha256") or "").strip().lower()
            other_seller = normalize_seller_name(other_fields.get("seller_name"))
            other_date = _parse_date(other_fields.get("issue_date"))
            other_amount = parse_number(other_fields.get("total_amount"))
            if invoice_number and other_invoice and invoice_number == other_invoice:
                duplicate_evidence["invoice"].append(
                    _evidence("invoice_number", data.get("invoice_number"), other_invoice_raw, "duplicate_invoice_number", expected=other_invoice_raw, document_id=other_id)
                )
            if normalized_sha and other_sha and normalized_sha == other_sha:
                duplicate_evidence["sha"].append(
                    _evidence("file_sha256", normalized_sha, other_sha, "duplicate_file_sha256", expected=other_sha, document_id=other_id)
                )
            if seller_key and other_seller and seller_key == other_seller and issue_date and other_date and amount is not None and other_amount is not None:
                if abs((issue_date - other_date).days) <= profile.get("fingerprint_date_tolerance_days", 1) and abs(amount - other_amount) <= 0.009:
                    duplicate_evidence["fingerprint"].append(
                        _evidence("seller_name+issue_date+total_amount", f"{data.get('seller_name')} | {data.get('issue_date')} | {amount:.2f}", f"{other_fields.get('seller_name')} | {other_fields.get('issue_date')} | {other_amount:.2f}", "duplicate_fingerprint", document_id=other_id)
                    )
        for check_key, title, bucket, flag_name, weight, message in (
            ("duplicate_invoice_number", "发票号重复", "invoice", "duplicate_invoice_number", 85, "疑似重复报销：规范化发票号码与历史单据完全一致"),
            ("duplicate_file_sha256", "文件指纹重复", "sha", "duplicate_file_sha256", 80, "疑似重复报销：文件 SHA-256 与历史单据一致"),
            ("duplicate_fingerprint", "交易指纹重复", "fingerprint", "duplicate_fingerprint", 75, "疑似重复报销：销售方、开票日期（±1 天）与金额同时一致"),
        ):
            triggered = bool(duplicate_evidence[bucket])
            flags[flag_name] = triggered
            checks.append(
                _check(
                    check_key,
                    title,
                    triggered=triggered,
                    severity="high",
                    weight=weight,
                    blocking=True,
                    message=message if triggered else f"未发现{title}",
                    evidence=duplicate_evidence[bucket],
                )
            )
        if duplicate_evidence["invoice"]:
            duplicate_of = str(duplicate_evidence["invoice"][0].get("document_id") or "")
        elif duplicate_evidence["sha"]:
            duplicate_of = str(duplicate_evidence["sha"][0].get("document_id") or "")
        elif duplicate_evidence["fingerprint"]:
            duplicate_of = str(duplicate_evidence["fingerprint"][0].get("document_id") or "")
        flags["duplicate_of"] = duplicate_of or None
    else:
        for check_key, title in (
            ("duplicate_invoice_number", "发票号重复"),
            ("duplicate_file_sha256", "文件指纹重复"),
            ("duplicate_fingerprint", "交易指纹重复"),
        ):
            checks.append(_check(check_key, title, triggered=False, severity="high", weight=0, message="人工已确认非重复，本项跳过", passed_message="人工已确认非重复，本项跳过"))
    checks.append(
        _check(
            "duplicate_scan_scope",
            "跨员工查重范围",
            triggered=False,
            severity="info",
            weight=0,
            message=f"已扫描全部历史单据（{len(docs)} 张），包含跨员工记录",
            evidence=[_evidence("employee_id", employee_id or "未指定", profile.get("duplicate_scan_scope"), "duplicate_invoice_number")]
            if employee_id
            else [],
        )
    )

    # 3. Split-invoice detection.
    caps = extract_category_caps(policy)
    category_key = normalize_seller_name(data.get("category"))
    category_cap = caps.get(category_key, caps.get("__default__", 2000.0))
    buyer_key = normalize_buyer_name(data.get("buyer_name"))
    window_days = int(profile.get("split_window_days") or 3)
    split_evidence: list[dict[str, Any]] = []
    split_total = float(amount or 0.0)
    split_docs: list[dict[str, Any]] = []
    duplicate_ids = {
        str(item.get("document_id"))
        for bucket in duplicate_evidence.values()
        for item in bucket
        if item.get("document_id")
    }
    seen_invoices: set[str] = set()
    seen_shas: set[str] = set()
    seen_fingerprints: list[tuple[date, float]] = []
    if (
        seller_key
        and buyer_key
        and issue_date
        and amount is not None
        and amount <= category_cap + 1e-9
        and not ignore_duplicates
    ):
        for doc in docs:
            other_id = str(doc.get("id") or "")
            if other_id in duplicate_ids:
                continue
            other_fields = _document_fields(doc)
            if normalize_seller_name(other_fields.get("seller_name")) != seller_key:
                continue
            if normalize_buyer_name(other_fields.get("buyer_name")) != buyer_key:
                continue
            other_date = _parse_date(other_fields.get("issue_date"))
            if not other_date or abs((other_date - issue_date).days) > window_days:
                continue
            other_category = normalize_seller_name(other_fields.get("category"))
            if category_key and other_category and other_category != category_key:
                continue
            other_amount = parse_number(other_fields.get("total_amount")) or 0.0
            if other_amount <= 0 or other_amount > category_cap + 1e-9:
                continue
            other_invoice = normalize_invoice_number(other_fields.get("invoice_number"))
            other_sha = str(doc.get("file_sha256") or "").strip().lower()
            if (other_invoice and other_invoice in seen_invoices) or (other_sha and other_sha in seen_shas):
                continue
            if any(
                abs((other_date - seen_date).days) <= 1 and abs(other_amount - seen_amount) <= 0.009
                for seen_date, seen_amount in seen_fingerprints
            ):
                continue
            if other_invoice:
                seen_invoices.add(other_invoice)
            if other_sha:
                seen_shas.add(other_sha)
            seen_fingerprints.append((other_date, other_amount))
            split_docs.append(doc)
            split_total += float(other_amount)
            split_evidence.append(
                _evidence(
                    "total_amount",
                    f"{other_fields.get('invoice_number') or other_id}: {other_amount:.2f}",
                    f"与当前单据同日窗口内，销售方与购买方一致",
                    "split_invoice_suspected",
                    expected=f"合计 ≤ {category_cap:.2f}",
                    document_id=other_id,
                )
            )
    split_triggered = len(split_docs) >= 1 and len(split_docs) + 1 >= 2 and split_total > category_cap + 1e-9
    flags["split_invoice_suspected"] = split_triggered
    if split_triggered:
        split_evidence.append(
            _evidence("category_limit", round(split_total, 2), f"{len(split_docs) + 1} 张单据合计", "split_invoice_suspected", expected=f"≤ {category_cap:.2f}")
        )
    checks.append(
        _check(
            "split_invoice_suspected",
            "拆票识别",
            triggered=split_triggered,
            severity="high",
            weight=65,
            blocking=True,
            message=f"疑似拆票：同销售方、同购买方 {window_days} 天内 {len(split_docs) + 1} 张单据合计 {split_total:.2f} 元，超过类别上限 {category_cap:.2f} 元" if split_triggered else "未发现拆票嫌疑",
            evidence=split_evidence if split_triggered else [],
        )
    )

    # 4. Buyer header validation against the configurable company profile.
    buyer_name = normalize_buyer_name(data.get("buyer_name"))
    buyer_tax_id = normalize_tax_id(data.get("buyer_tax_id"))
    entities = profile.get("entities") or []
    mismatch = False
    expected_display: list[str] = []
    if entities and (buyer_name or buyer_tax_id):
        matched = False
        for entity in entities:
            entity_name = entity.get("name") or ""
            entity_tax = entity.get("tax_id") or ""
            name_ok = not buyer_name or not entity_name or buyer_name == entity_name
            tax_ok = not buyer_tax_id or not entity_tax or buyer_tax_id == entity_tax
            # A provided value must match at least one entity; if both are provided
            # they must match the same entity pair.
            if (buyer_name and buyer_name == entity_name and (not buyer_tax_id or buyer_tax_id == entity_tax)) or (
                buyer_tax_id and buyer_tax_id == entity_tax and (not buyer_name or buyer_name == entity_name)
            ):
                matched = True
                break
        mismatch = not matched
        expected_display = [f"{item.get('display_name')} / {item.get('display_tax_id')}" for item in entities]
    effect = str(profile.get("buyer_mismatch_effect") or "block").lower()
    header_blocking = mismatch and effect == "block"
    flags["buyer_mismatch"] = mismatch
    checks.append(
        _check(
            "buyer_mismatch",
            "购买方抬头校验",
            triggered=mismatch,
            severity="high" if header_blocking else "medium",
            weight=45 if header_blocking else 20,
            blocking=header_blocking,
            message="购买方名称或税号与公司档案不一致" if mismatch else "购买方抬头与公司档案一致（或票据未载明）",
            evidence=[_evidence("buyer_name/buyer_tax_id", f"{data.get('buyer_name') or '—'} / {data.get('buyer_tax_id') or '—'}", expected_display, "buyer_mismatch", expected=expected_display[0] if expected_display else "")] if mismatch else [],
        )
    )

    # 5. Human edit tampering.
    current_edits = list(human_edits or [])
    amount_raised_edits = [
        edit for edit in current_edits
        if edit.get("field") == "total_amount"
        and (edit.get("risk_level") == "high" or edit.get("change_type") == "amount_increased")
    ]
    if amount_raised_edits:
        edit = amount_raised_edits[0]
        checks.append(
            _check(
                "human_edit_amount_raised",
                "人工改值：金额调高",
                triggered=True,
                severity="high",
                weight=75,
                blocking=False,
                message=f"人工将{edit.get('label', edit.get('field'))}从 {edit.get('before')} 调高到 {edit.get('after')}，需复核并留痕",
                evidence=[_evidence(str(edit.get("field")), edit.get("after"), edit.get("before"), "human_edit_amount_raised", expected="与 AI 抽取快照一致")],
            )
        )
    else:
        checks.append(
            _check(
                "human_edit_amount_raised",
                "人工改值：金额调高",
                triggered=False,
                severity="high",
                weight=0,
                message="未发现金额调高",
            )
        )
    identity_edits = [
        edit for edit in current_edits
        if edit.get("change_type") == "identity_modified"
    ]
    if identity_edits:
        edit = identity_edits[0]
        checks.append(
            _check(
                "human_edit_identity_modified",
                "人工改值：票据身份字段篡改",
                triggered=True,
                severity="high",
                weight=70,
                blocking=False,
                message=f"人工修改了关键身份字段「{edit.get('label', edit.get('field'))}」：{edit.get('before')} → {edit.get('after')}",
                evidence=[_evidence(str(edit.get("field")), edit.get("after"), edit.get("before"), "human_edit_identity_modified", expected="与 AI 抽取快照一致")],
            )
        )
    else:
        checks.append(
            _check(
                "human_edit_identity_modified",
                "人工改值：票据身份字段篡改",
                triggered=False,
                severity="high",
                weight=0,
                message="未发现身份字段篡改",
            )
        )
    if current_edits:
        checks.append(
            _check(
                "human_edit_modified",
                "人工改值留痕",
                triggered=True,
                severity="medium" if any(edit.get("risk_level") in {"high", "medium"} for edit in current_edits) else "low",
                weight=10 if not amount_raised_edits and not identity_edits else 0,
                blocking=False,
                message=f"人工已修改 {len(current_edits)} 个字段，diff 已记录",
                evidence=[_evidence(str(edit.get("field")), edit.get("after"), edit.get("before"), "human_edit_modified") for edit in current_edits],
            )
        )

    # 5.5 Supplier watchlist, FX conversion, budgets and team-level anomalies.
    seller_profile = suppliers if suppliers is not None else load_suppliers()
    seller_key = normalize_seller_name(data.get("seller_name"))
    seller_tax = normalize_tax_id(data.get("seller_tax_id") or "")
    supplier_hit_kind = ""
    supplier_hit_reason = ""
    supplier_evidence: list[dict[str, Any]] = []
    for kind, blocking_flag in (("blacklist", "supplier_blacklisted"), ("watchlist", "supplier_watched")):
        for entry in seller_profile.get(kind) or []:
            if not isinstance(entry, dict):
                continue
            entry_name = normalize_seller_name(entry.get("name"))
            entry_tax = normalize_tax_id(entry.get("tax_id"))
            if (seller_key and entry_name and seller_key == entry_name) or (seller_tax and entry_tax and seller_tax == entry_tax):
                supplier_hit_kind = kind
                supplier_hit_reason = str(entry.get("reason") or ("黑名单商户" if kind == "blacklist" else "关注名单商户"))
                flags[blocking_flag] = True
                supplier_evidence.append(
                    _evidence(
                        "seller_name",
                        data.get("seller_name"),
                        entry.get("name") or entry.get("tax_id"),
                        f"supplier_{kind}",
                        expected="非风险商户",
                    )
                )
        if supplier_hit_kind:
            break
    checks.append(
        _check(
            "supplier_risk",
            "供应商/商户名单校验",
            triggered=bool(supplier_hit_kind),
            severity="high" if supplier_hit_kind == "blacklist" else "medium",
            weight=55 if supplier_hit_kind == "blacklist" else 20,
            blocking=supplier_hit_kind == "blacklist",
            message=f"商户命中{'黑名单' if supplier_hit_kind == 'blacklist' else '关注名单'}：{supplier_hit_reason}" if supplier_hit_kind else "商户未命中风险名单",
            evidence=supplier_evidence,
        )
    )

    rate_config = exchange_rates if exchange_rates is not None else load_exchange_rates()
    conversion = convert_amount(data.get("total_amount"), data.get("currency"), exchange_rates=rate_config)
    flags["base_currency"] = conversion["base_currency"]
    flags["base_amount"] = conversion["base_amount"]
    flags["exchange_rate"] = conversion["exchange_rate"]
    flags["rate_date"] = conversion["rate_date"]
    non_base_currency = conversion["original_currency"] != conversion["base_currency"]
    fx_missing = bool(non_base_currency and not conversion["available"])
    flags["fx_rate_missing"] = fx_missing
    if non_base_currency:
        checks.append(
            _check(
                "fx_conversion",
                "外币折算",
                triggered=fx_missing,
                severity="high",
                weight=50,
                blocking=True,
                message=f"缺少 {conversion['original_currency']} 汇率，无法折算为 {conversion['base_currency']}" if fx_missing else f"{conversion['original_currency']} 按 {conversion['exchange_rate']} 折算为 {conversion['base_amount']:.2f} {conversion['base_currency']}",
                evidence=[_evidence("currency", conversion["original_currency"], f"rate={conversion['exchange_rate']}", "fx_conversion", expected=f"折算为 {conversion['base_currency']}")],
            )
        )

    ctx = dict(context or {})
    scoped_context = {
        "employee_id": str(ctx.get("employee_id") or employee_id or ""),
        "department": str(ctx.get("department") or ""),
        "cost_center": str(ctx.get("cost_center") or ""),
        "project_code": str(ctx.get("project_code") or ""),
    }
    budget_config = budgets if budgets is not None else load_budgets()
    budget_scope = determine_budget_scope(scoped_context, budget_config)
    if budget_scope:
        month = today.isoformat()[:7]
        spent = 0.0
        used_docs: list[dict[str, Any]] = []
        for doc in docs:
            doc_month = str(doc.get("created_at") or "")[:7]
            doc_fields = _document_fields(doc)
            if doc_month and doc_month != month:
                continue
            status = str(doc.get("status") or "")
            if status not in {"submitted", "completed", "confirmed_test_mode", "approved"}:
                continue
            if budget_scope["scope"] == "project" and str(doc.get("project_code") or "") != budget_scope["key"]:
                continue
            if budget_scope["scope"] == "cost_center" and str(doc.get("cost_center") or "") != budget_scope["key"]:
                continue
            if budget_scope["scope"] == "department" and str(doc.get("department") or "") != budget_scope["key"]:
                continue
            if budget_scope["scope"] in {"employee", "employee_default"} and str(doc.get("employee_id") or "") != budget_scope["key"]:
                continue
            doc_conv = convert_amount(doc_fields.get("total_amount"), doc_fields.get("currency"), exchange_rates=rate_config)
            doc_amount = float(doc_conv.get("base_amount") or doc_conv.get("original_amount") or 0.0)
            spent += doc_amount
            used_docs.append({"id": doc.get("id"), "amount": doc_amount})
        current_base = float(conversion.get("base_amount") or conversion.get("original_amount") or amount or 0.0)
        projected = round(spent + current_base, 2)
        exceeded = projected > budget_scope["monthly_limit"] + 1e-9
        flags["budget_exceeded"] = exceeded
        budget_label = {
            "project": "项目预算",
            "cost_center": "成本中心预算",
            "department": "部门预算",
            "employee": "员工月度预算",
            "employee_default": "员工默认月度预算",
        }.get(budget_scope["scope"], "预算")
        checks.append(
            _check(
                "budget_exceeded",
                "预算余额校验",
                triggered=exceeded,
                severity="medium",
                weight=40,
                blocking=False,
                message=(
                    f"{budget_label}超支：本月已用 {spent:.2f} + 本单 {current_base:.2f} = {projected:.2f}，超过上限 {budget_scope['monthly_limit']:.2f}"
                    if exceeded
                    else f"{budget_label}充足：预计累计 {projected:.2f} / {budget_scope['monthly_limit']:.2f}"
                ),
                evidence=[
                    _evidence(
                        f"{budget_scope['scope']}:{budget_scope['key']}",
                        projected,
                        budget_scope["monthly_limit"],
                        "budget_exceeded",
                        expected=f"≤ {budget_scope['monthly_limit']:.2f}",
                    )
                ],
            )
        )

    # Team-level concentration: multiple employees claiming at the same merchant within a short window.
    if issue_date and amount is not None:
        related = []
        for doc in docs:
            doc_fields = _document_fields(doc)
            other_seller = normalize_seller_name(doc_fields.get("seller_name"))
            other_date = _parse_date(doc_fields.get("issue_date"))
            if not other_seller or other_seller != seller_key or other_date is None:
                continue
            if abs((other_date - issue_date).days) > 2:
                continue
            related.append(doc)
        employees = {str(doc.get("employee_id") or "") for doc in related}
        if scoped_context["employee_id"]:
            employees.add(scoped_context["employee_id"])
        employees.discard("")
        same_employee_same_day = [
            doc
            for doc in related
            if scoped_context["employee_id"]
            and str(doc.get("employee_id") or "") == scoped_context["employee_id"]
            and _parse_date(_document_fields(doc).get("issue_date")) == issue_date
        ]
        team_triggered = len(employees) >= 3 or len(same_employee_same_day) >= 2
        flags["team_anomaly"] = team_triggered
        if related or team_triggered:
            checks.append(
                _check(
                    "team_anomaly",
                    "团队集中报销异常",
                    triggered=team_triggered,
                    severity="medium",
                    weight=25,
                    blocking=False,
                    message=(
                        f"同一商户 {issue_date.isoformat()} 前后 2 天内出现 {len(employees)} 名员工或同一员工多笔报销，建议复核"
                        if team_triggered
                        else "未发现同商户集中报销异常"
                    ),
                    evidence=[
                        _evidence(
                            "seller_name+employee_id",
                            f"{data.get('seller_name')} | {len(employees)} 人 / 同日 {len(same_employee_same_day) + 1} 笔",
                            [str(doc.get("id") or "") for doc in related[:5]],
                            "team_anomaly",
                        )
                    ] if team_triggered else [],
                )
            )

    # Optional external/mock invoice verification state.
    if invoice_verification:
        verification_valid = bool(invoice_verification.get("valid", True)) and str(invoice_verification.get("status") or "") in {"verified", "valid", "passed"}
        flags["invoice_verification_failed"] = not verification_valid
        checks.append(
            _check(
                "invoice_verification",
                "发票查验",
                triggered=not verification_valid,
                severity="high",
                weight=60,
                blocking=not verification_valid,
                message=str(invoice_verification.get("message") or ("发票查验通过" if verification_valid else "发票查验未通过")),
                evidence=[
                    _evidence(
                        "invoice_number",
                        invoice_verification.get("invoice_number") or data.get("invoice_number"),
                        invoice_verification.get("status"),
                        "invoice_verification",
                        expected="verified",
                    )
                ] if not verification_valid else [],
            )
        )

    # 6. Low confidence / missing supporting evidence.
    low_fields = list(low_confidence_fields or [])
    critical_low = [key for key in CRITICAL_FIELDS if key in low_fields or float((field_confidence or {}).get(key, 1.0)) < 0.6]
    missing_required = [key for key in ("seller_name", "issue_date", "total_amount", "category") if not data.get(key)]
    missing_line_items = bool("发票" in str(data.get("document_type") or "")) and not data.get("line_items")
    confidence_triggered = bool(critical_low or missing_required or missing_line_items)
    confidence_evidence = [
        _evidence(key, (field_confidence or {}).get(key, 0.0), 0.6, "low_confidence_fields", expected="≥ 0.6")
        for key in critical_low
    ]
    if missing_line_items:
        confidence_evidence.append(_evidence("line_items", [], "发票需载明明细", "low_confidence_fields"))
    checks.append(
        _check(
            "low_confidence_or_missing_fields",
            "关键字段置信度与完整性",
            triggered=confidence_triggered,
            severity="medium",
            weight=min(30, 12 * max(len(critical_low), 1) + (8 if missing_line_items else 0)) if confidence_triggered else 0,
            blocking=False,
            message=f"关键字段置信度偏低或缺失：{'、'.join(critical_low or missing_required) or '票面明细缺失'}，需要人工复核" if confidence_triggered else "关键字段置信度与完整性通过",
            evidence=confidence_evidence,
        )
    )

    raw_score = sum(int(check.get("score") or 0) for check in checks)
    score = max(0, min(100, raw_score))
    threshold = extract_risk_threshold(policy)
    level = "high" if score >= threshold else "medium" if score >= 40 else "low"
    blocking_findings = [check for check in checks if check.get("blocking") and check.get("status") == "triggered"]
    return {
        "risk_score": score,
        "score": score,
        "risk_level": level,
        "threshold": threshold,
        "requires_review": score >= threshold,
        "status": "blocked" if blocking_findings else "high" if score >= threshold else "medium" if score >= 40 else "low",
        "checks": checks,
        "triggered_checks": [check for check in checks if check.get("status") == "triggered"],
        "flags": flags,
        "duplicate_of": duplicate_of,
        "blocking_findings": blocking_findings,
        "human_edits": current_edits,
        "evaluated_at": today.isoformat(),
        "policy_id": (policy or {}).get("id"),
        "policy_version": (policy or {}).get("version"),
    }
