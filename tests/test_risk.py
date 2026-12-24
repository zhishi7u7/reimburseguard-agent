from fastapi.testclient import TestClient

from app.dashboard import build_dashboard
from app.main import create_app
from app.policy_engine import evaluate_policy_rules, load_default_policy
from app.risk import (
    compute_human_edits,
    evaluate_risk,
    load_company_profile,
    normalize_invoice_number,
)


def _fields(**overrides):
    base = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "INV-1001",
        "issue_date": "2026-07-01",
        "buyer_name": "杭州澄川智能科技有限公司",
        "buyer_tax_id": "91330100MA7ZP0000Q",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "currency": "CNY",
        "confidence": 0.9,
    }
    base.update(overrides)
    return base


def _check(risk, key):
    return next(item for item in risk["checks"] if item["key"] == key)


def test_invoice_number_normalization_removes_spaces_and_fullwidth():
    assert normalize_invoice_number(" １２３４ ５６７８ ") == "12345678"
    assert normalize_invoice_number("ab-12 34") == "AB-1234"


def test_duplicate_invoice_detected_across_employees_with_evidence():
    existing = [
        {"id": "doc-e1", "employee_id": "E001", "status": "submitted", "fields": _fields(invoice_number="１２３４ ５６７８")}
    ]
    risk = evaluate_risk(
        _fields(invoice_number="12345678"),
        existing,
        document_id="doc-e2",
        employee_id="E002",
        evaluation_date="2026-07-10",
    )
    check = _check(risk, "duplicate_invoice_number")
    assert check["status"] == "triggered"
    assert check["blocking"] is True
    assert check["evidence"][0]["document_id"] == "doc-e1"
    assert check["evidence"][0]["rule_key"] == "duplicate_invoice_number"
    assert risk["duplicate_of"] == "doc-e1"
    assert risk["flags"]["duplicate_invoice_number"] is True
    assert risk["risk_score"] >= 85


def test_fingerprint_duplicate_uses_normalized_seller_date_tolerance_and_amount():
    existing = [
        {
            "id": "doc-old",
            "fields": _fields(
                invoice_number="OTHER-999",
                seller_name="上海智造科技 有限公司",
                issue_date="2026-07-02",
                total_amount=109.0,
            ),
        }
    ]
    risk = evaluate_risk(_fields(), existing, evaluation_date="2026-07-10")
    check = _check(risk, "duplicate_fingerprint")
    assert check["status"] == "triggered"
    assert check["evidence"][0]["document_id"] == "doc-old"
    assert risk["flags"]["duplicate_fingerprint"] is True

    outside_tolerance = evaluate_risk(
        _fields(), [{**existing[0], "fields": {**existing[0]["fields"], "issue_date": "2026-07-03"}}],
        evaluation_date="2026-07-10",
    )
    assert _check(outside_tolerance, "duplicate_fingerprint")["status"] == "passed"


def test_file_sha256_duplicate_is_detected():
    existing = [{"id": "doc-sha", "file_sha256": "abc123", "fields": _fields(invoice_number="DIFFERENT")}]
    risk = evaluate_risk(_fields(), existing, file_sha256="ABC123", evaluation_date="2026-07-10")
    check = _check(risk, "duplicate_file_sha256")
    assert check["status"] == "triggered"
    assert check["evidence"][0]["compared_to"] == "abc123"
    assert risk["duplicate_of"] == "doc-sha"


def test_split_invoice_detected_for_same_seller_buyer_window_and_category_cap():
    category = "餐饮"
    current = _fields(
        seller_name="城南咖啡",
        invoice_number="MEAL-C",
        issue_date="2026-07-05",
        total_amount=40.0,
        subtotal_amount=40.0,
        tax_amount=0.0,
        category=category,
    )
    existing = [
        {
            "id": "meal-a",
            "fields": {**current, "invoice_number": "MEAL-A", "issue_date": "2026-07-03", "total_amount": 180.0, "subtotal_amount": 180.0},
        },
        {
            "id": "meal-b",
            "fields": {**current, "invoice_number": "MEAL-B", "issue_date": "2026-07-06", "total_amount": 150.0, "subtotal_amount": 150.0},
        },
    ]
    risk = evaluate_risk(
        current, existing, document_id="meal-c", evaluation_date="2026-07-10", policy=load_default_policy()
    )
    check = _check(risk, "split_invoice_suspected")
    assert check["status"] == "triggered"
    assert check["blocking"] is True
    assert {item["document_id"] for item in check["evidence"] if item.get("document_id")} == {"meal-a", "meal-b"}
    assert "370.00" in check["message"]
    assert "300.00" in check["message"]
    assert risk["flags"]["split_invoice_suspected"] is True

    unrelated_buyer = [
        {**doc, "fields": {**doc["fields"], "buyer_name": "另一家公司", "buyer_tax_id": "OTHER"}}
        for doc in existing
    ]
    risk_other = evaluate_risk(current, unrelated_buyer, document_id="meal-c", evaluation_date="2026-07-10")
    assert _check(risk_other, "split_invoice_suspected")["status"] == "passed"


def test_split_check_ignores_duplicate_copies_and_already_over_cap_single_document():
    current = _fields(
        seller_name="上海智造科技有限公司",
        invoice_number="OFFICE-CURRENT",
        issue_date="2026-12-10",
        subtotal_amount=500.0,
        tax_amount=0.0,
        total_amount=500.0,
        category="办公/云服务",
    )
    copies = [
        {
            "id": f"copy-{index}",
            "fields": {**current, "invoice_number": "OFFICE-OLD", "issue_date": "2026-12-09", "subtotal_amount": 400.0, "total_amount": 400.0},
        }
        for index in range(3)
    ]
    deduped = evaluate_risk(current, copies, document_id="office-current", evaluation_date="2026-12-20", policy=load_default_policy())
    assert _check(deduped, "split_invoice_suspected")["status"] == "passed"

    over_cap_current = {**current, "total_amount": 1809.0, "subtotal_amount": 1809.0}
    large_existing = [{"id": "large-old", "fields": {**current, "invoice_number": "OFFICE-OLD-2", "total_amount": 1180.0, "subtotal_amount": 1180.0}}]
    over_cap = evaluate_risk(over_cap_current, large_existing, document_id="large-current", evaluation_date="2026-12-20", policy=load_default_policy())
    assert _check(over_cap, "split_invoice_suspected")["status"] == "passed"


def test_buyer_header_mismatch_blocks_or_warns_by_profile_and_flows_to_policy():
    fields = _fields(buyer_name="无关贸易有限公司", buyer_tax_id="91330000WRONG0001")
    risk = evaluate_risk(fields, [], evaluation_date="2026-07-10")
    check = _check(risk, "buyer_mismatch")
    assert check["status"] == "triggered"
    assert check["blocking"] is True
    assert "杭州澄川智能科技有限公司" in str(check["evidence"][0]["expected"])

    warn_profile = {**load_company_profile(), "buyer_mismatch_effect": "warn"}
    warn_risk = evaluate_risk(fields, [], evaluation_date="2026-07-10", company_profile=warn_profile)
    assert _check(warn_risk, "buyer_mismatch")["blocking"] is False
    assert _check(warn_risk, "buyer_mismatch")["score"] == 20

    policy_result = evaluate_policy_rules(
        load_default_policy(),
        fields,
        {"evaluation_date": "2026-07-10", "risk_result": risk},
    )
    assert policy_result["policy_id"] == "policy-default-v1"


def test_basic_legality_checks_future_date_nonpositive_amount_and_currency():
    future = evaluate_risk(_fields(issue_date="2026-07-11"), [], evaluation_date="2026-07-10")
    assert _check(future, "legal_issue_date")["status"] == "triggered"
    assert _check(future, "legal_issue_date")["blocking"] is True

    zero = evaluate_risk(_fields(total_amount=0.0), [], evaluation_date="2026-07-10")
    assert _check(zero, "legal_amount")["status"] == "triggered"
    assert _check(zero, "legal_amount")["blocking"] is True

    unsupported = evaluate_risk(_fields(currency="XYZ"), [], evaluation_date="2026-07-10")
    assert _check(unsupported, "legal_currency")["status"] == "triggered"
    assert _check(unsupported, "legal_currency")["blocking"] is True
    assert unsupported["flags"]["unsupported_currency"] is True


def test_human_amount_increase_is_high_risk_diff_and_triggers_risk_threshold():
    snapshot = _fields(total_amount=109.0, subtotal_amount=100.0, tax_amount=9.0)
    edited = _fields(total_amount=1809.0, subtotal_amount=1800.0, tax_amount=9.0)
    edits = compute_human_edits(snapshot, edited)
    total_edit = next(item for item in edits if item["field"] == "total_amount")
    assert total_edit["before"] == 109.0
    assert total_edit["after"] == 1809.0
    assert total_edit["delta"] == 1700.0
    assert total_edit["risk_level"] == "high"
    assert total_edit["change_type"] == "amount_increased"

    risk = evaluate_risk(
        edited, [], human_edits=edits, evaluation_date="2026-07-10", policy=load_default_policy()
    )
    check = _check(risk, "human_edit_amount_raised")
    assert check["status"] == "triggered"
    assert check["severity"] == "high"
    assert check["evidence"][0]["compared_to"] == 109.0
    assert risk["risk_score"] >= 75
    assert risk["requires_review"] is True

    policy_result = evaluate_policy_rules(
        load_default_policy(), edited, {"evaluation_date": "2026-07-10", "risk_result": risk}
    )
    assert policy_result["status"] == "blocked"
    assert any(rule["rule_key"] == "high_risk_threshold" for rule in policy_result["matched_rules"])
    assert "风险分" in "\n".join(policy_result["blockers"])


def test_reverting_human_edit_removes_diff():
    snapshot = _fields(total_amount=109.0)
    edits = compute_human_edits(snapshot, _fields(total_amount=200.0))
    assert edits
    reverted = compute_human_edits(snapshot, snapshot)
    assert reverted == []


def test_api_patch_records_human_edits_diff_and_blocks_on_policy_check(tmp_path):
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    client = TestClient(app)
    client.post("/api/transactions/seed")
    text = """增值税电子普通发票
发票代码: 044002100111
发票号码: 12345678
开票日期: 2026年06月30日
销售方名称: 上海智造科技有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
金额 ￥100.00
税额 ￥9.00
价税合计 ￥109.00
项目名称: 云服务费
支付方式: 企业卡
"""
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", text.encode(), "text/plain")},
    ).json()
    agent = client.post(f"/api/documents/{created['id']}/agent-run")
    assert agent.status_code == 200

    patched = client.patch(
        f"/api/documents/{created['id']}",
        json={"fields": {"total_amount": 1809.0, "subtotal_amount": 1800.0}},
    )
    assert patched.status_code == 200
    document = patched.json()
    assert document["ai_fields_snapshot"]["total_amount"] == 109.0
    assert document["fields"]["total_amount"] == 1809.0
    assert document["human_edits"]
    assert any(item["risk_level"] == "high" and item["field"] == "total_amount" for item in document["human_edits"])
    assert document["risk_result"]["risk_score"] >= 75
    assert any(item["key"] == "human_edit_amount_raised" and item["status"] == "triggered" for item in document["risk_result"]["checks"])

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    fields_event = next(item for item in audit if item["event_type"] == "fields_updated")
    assert any(item["field"] == "total_amount" for item in fields_event["detail"]["human_edits"])
    assert fields_event["detail"]["high_risk_edits"]

    checked = client.post(f"/api/documents/{created['id']}/policy-check")
    assert checked.status_code == 200
    result = checked.json()
    assert result["status"] == "blocked"
    assert any(item["rule_key"] == "high_risk_threshold" for item in result["matched_rules"])
    stored = client.get(f"/api/documents/{created['id']}").json()
    assert stored["policy_status"] == "blocked"
    assert stored["risk_score"] >= 75
    assert any(item["key"] == "human_edit_amount_raised" for item in stored["risk_result"]["triggered_checks"])


def test_dashboard_reports_risk_distribution_and_interception_statistics():
    documents = [
        {
            "id": "d1",
            "status": "needs_review",
            "policy_status": "blocked",
            "processing_stage": "blocked",
            "fields": {"category": "餐饮", "total_amount": 100.0},
            "risk_score": 90,
            "risk_result": {
                "risk_score": 90,
                "risk_level": "high",
                "threshold": 70,
                "requires_review": True,
                "blocking_findings": [{"key": "split_invoice_suspected"}],
                "triggered_checks": [
                    {"key": "split_invoice_suspected", "title": "拆票识别"},
                    {"key": "human_edit_amount_raised", "title": "人工改值：金额调高"},
                ],
            },
            "policy_result": {"matched_rules": [{"clause_ref": "第 8.1 条 高风险报销必须转人工复核", "rule_key": "high_risk_threshold"}]},
        },
        {
            "id": "d2",
            "status": "ready",
            "policy_status": "pass",
            "processing_stage": "auto_ready",
            "fields": {"category": "办公/云服务", "total_amount": 109.0},
            "risk_score": 0,
            "risk_result": {"risk_score": 0, "risk_level": "low", "threshold": 70, "triggered_checks": []},
            "policy_result": {"matched_rules": []},
        },
        {
            "id": "d3",
            "status": "needs_review",
            "policy_status": "warning",
            "processing_stage": "needs_human_review",
            "fields": {"category": "餐饮", "total_amount": 60.0},
            "risk_score": 48,
            "risk_result": {
                "risk_score": 48,
                "risk_level": "medium",
                "threshold": 70,
                "triggered_checks": [{"key": "low_confidence_or_missing_fields", "title": "关键字段置信度与完整性"}],
            },
            "policy_result": {"matched_rules": []},
        },
    ]
    dashboard = build_dashboard(documents, [], [])
    assert dashboard["risk_distribution"] == {"low": 1, "medium": 1, "high": 1}
    assert dashboard["risk_intercepted_count"] == 1
    assert {"key": "split_invoice_suspected", "title": "拆票识别", "count": 1} in dashboard["risk_triggered_checks"]
    assert {"key": "human_edit_amount_raised", "title": "人工改值：金额调高", "count": 1} in dashboard["risk_triggered_checks"]
    assert dashboard["policy_clause_hits"][0]["count"] == 1


def test_api_header_mismatch_blocks_document_and_exposes_evidence(tmp_path):
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    client = TestClient(app)
    text = """增值税电子普通发票
发票号码: HEADER-001
开票日期: 2026年07月01日
销售方名称: 上海智造科技有限公司
购买方名称: 无关贸易有限公司
纳税人识别号: 91330000WRONG0001
金额 ￥100.00
税额 ￥9.00
价税合计 ￥109.00
项目名称: 云服务费
"""
    created = client.post(
        "/api/documents",
        files={"file": ("header.txt", text.encode(), "text/plain")},
        data={"employee_id": "E900", "employee_grade": "P6", "city_tier": "1", "evaluation_date": "2026-07-10"},
    ).json()
    result = client.post(f"/api/documents/{created['id']}/policy-check").json()
    assert result["status"] == "blocked"
    assert "购买方名称或税号与公司档案不一致" in result["blockers"]
    check = next(item for item in result["risk_result"]["checks"] if item["key"] == "buyer_mismatch")
    assert check["status"] == "triggered"
    assert check["blocking"] is True
    assert check["evidence"][0]["rule_key"] == "buyer_mismatch"
    assert "无关贸易有限公司" in str(check["evidence"][0]["value"])
    stored = client.get(f"/api/documents/{created['id']}").json()
    assert stored["risk_score"] >= 45
    assert any(item["key"] == "buyer_mismatch" for item in stored["risk_result"]["triggered_checks"])
