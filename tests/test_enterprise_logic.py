from app.dashboard import build_dashboard
from app.intelligence import build_field_intelligence, decide_processing_stage
from app.matching import score_transaction_match
from app.policy import evaluate_policy


def test_field_intelligence_marks_present_fields_and_low_confidence_gaps():
    fields = {
        "document_type": "小票",
        "seller_name": "城南咖啡",
        "issue_date": "2026-06-29",
        "total_amount": 42.5,
        "category": "餐饮",
        "confidence": 0.58,
    }

    intelligence = build_field_intelligence(fields, ocr_text="城南咖啡 小票 合计 42.50", source="rules")

    assert intelligence["field_confidence"]["seller_name"] >= 0.7
    assert intelligence["field_confidence"]["invoice_number"] < 0.4
    assert intelligence["field_sources"]["seller_name"] == "rules"
    assert "invoice_number" in intelligence["low_confidence_fields"]
    assert decide_processing_stage(fields, intelligence, {"status": "warning"}) == "needs_human_review"


def test_field_intelligence_fuses_llm_confidence_with_real_evidence():
    fields = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "",
        "issue_date": "2026-06-30",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "payment_method": "企业卡",
        "confidence": 0.91,
    }
    ocr_text = """
    销售方名称: 上海智造科技有限公司
    开票日期: 2026年06月30日
    金额 ￥100.00
    税额 ￥9.00
    价税合计 ￥109.00
    项目名称: 云服务费
    """

    intelligence = build_field_intelligence(
        fields,
        ocr_text=ocr_text,
        source="llm",
        llm_field_confidence={
            "seller_name": 0.82,
            "issue_date": 0.78,
            "subtotal_amount": 0.9,
            "tax_amount": 0.88,
            "total_amount": 0.96,
            "invoice_number": 0.32,
        },
    )

    confidence = intelligence["field_confidence"]

    assert confidence["total_amount"] > confidence["seller_name"]
    assert confidence["seller_name"] >= 0.75
    assert confidence["invoice_number"] < 0.6
    assert len({confidence["seller_name"], confidence["issue_date"], confidence["total_amount"]}) > 1
    assert intelligence["field_sources"]["total_amount"].startswith("llm")
    assert "invoice_number" in intelligence["low_confidence_fields"]


def test_invoice_low_confidence_line_items_require_human_review():
    fields = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "12345678",
        "issue_date": "2026-06-30",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "payment_method": "企业卡",
        "line_items": [],
        "confidence": 0.91,
    }
    intelligence = build_field_intelligence(fields, ocr_text="价税合计 ￥109.00 云服务费", source="llm")

    assert "line_items" in intelligence["low_confidence_fields"]
    assert decide_processing_stage(fields, intelligence, {"status": "pass"}) == "needs_human_review"


def test_policy_warns_when_invoice_line_items_have_low_confidence():
    fields = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "12345678",
        "issue_date": "2026-06-30",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "line_items": [],
        "confidence": 0.91,
    }
    validation = {"valid": True, "errors": [], "warnings": []}

    result = evaluate_policy(
        fields,
        validation,
        field_confidence={
            "seller_name": 0.92,
            "issue_date": 0.9,
            "total_amount": 0.91,
            "category": 0.88,
            "line_items": 0.22,
        },
    )

    assert result["status"] == "warning"
    assert "明细项目置信度偏低，需要人工复核" in result["warnings"]


def test_transaction_match_scores_exact_merchant_date_and_amount_highest():
    fields = {
        "seller_name": "上海智造科技有限公司",
        "issue_date": "2026-06-30",
        "total_amount": 109.0,
    }
    candidates = [
        {
            "id": "tx-1",
            "merchant": "上海智造科技有限公司",
            "transaction_date": "2026-06-30",
            "amount": 109.0,
            "category": "办公/云服务",
        },
        {
            "id": "tx-2",
            "merchant": "城南咖啡",
            "transaction_date": "2026-06-30",
            "amount": 42.5,
            "category": "餐饮",
        },
    ]

    result = score_transaction_match(fields, candidates)

    assert result["matched"] is True
    assert result["transaction"]["id"] == "tx-1"
    assert result["score"] >= 0.9
    assert "商户一致" in result["reasons"]


def test_policy_blocks_duplicates_and_amount_over_limit():
    fields = {
        "document_type": "发票",
        "seller_name": "高端酒店",
        "invoice_number": "INV-1",
        "issue_date": "2026-06-30",
        "total_amount": 3000.0,
        "category": "差旅住宿",
        "confidence": 0.95,
    }
    validation = {"valid": True, "errors": [], "warnings": []}

    result = evaluate_policy(
        fields,
        validation,
        duplicate_of="existing-doc",
        match_result={"matched": False, "score": 0.2, "reasons": ["未匹配交易"]},
    )

    assert result["status"] == "blocked"
    assert "疑似重复报销" in result["blockers"]
    assert "单笔金额超过 2000.00 元" in result["blockers"]
    assert "未匹配企业卡交易" in result["warnings"]


def test_policy_blocks_corporate_mode_without_card_match():
    fields = {
        "document_type": "发票",
        "seller_name": "未知商户",
        "invoice_number": "INV-CORP-1",
        "issue_date": "2026-07-01",
        "total_amount": 109.0,
        "category": "办公/云服务",
        "confidence": 0.95,
    }
    validation = {"valid": True, "errors": [], "warnings": []}

    result = evaluate_policy(
        fields,
        validation,
        reimbursement_mode="corporate",
        match_result={"matched": False, "reasons": ["没有相近流水"]},
    )

    assert result["status"] == "blocked"
    assert "企业卡核销需匹配到企业卡交易记录" in result["blockers"]


def test_policy_allows_personal_mode_without_card_match_when_payment_info_complete():
    fields = {
        "document_type": "发票",
        "seller_name": "城南咖啡",
        "invoice_number": "INV-PER-1",
        "issue_date": "2026-07-01",
        "total_amount": 42.5,
        "category": "餐饮",
        "confidence": 0.95,
    }
    validation = {"valid": True, "errors": [], "warnings": []}

    missing = evaluate_policy(fields, validation, reimbursement_mode="personal", reimbursement_info={})
    complete = evaluate_policy(
        fields,
        validation,
        reimbursement_mode="personal",
        reimbursement_info={
            "reimburser_name": "陈晨",
            "payee_account": "6222000011112222",
            "payee_bank": "招商银行",
        },
        match_result={"matched": False, "reasons": ["个人垫付不要求企业卡流水"]},
    )

    assert missing["status"] == "blocked"
    assert "个人垫付需填写报销人与收款账户信息" in missing["blockers"]
    assert complete["status"] == "pass"
    assert "个人垫付：无需匹配企业卡交易" in complete["explanations"]
    assert "未匹配企业卡交易" not in complete["warnings"]


def test_dashboard_summarizes_automation_rate_and_category_spend():
    documents = [
        {
            "id": "doc-1",
            "status": "submitted",
            "policy_status": "pass",
            "processing_stage": "auto_ready",
            "fields": {"category": "办公/云服务", "total_amount": 109.0},
        },
        {
            "id": "doc-2",
            "status": "needs_review",
            "policy_status": "blocked",
            "processing_stage": "blocked",
            "fields": {"category": "餐饮", "total_amount": 42.5},
        },
    ]

    dashboard = build_dashboard(documents, expense_records=[{"id": "r1"}], audit_events=[])

    assert dashboard["total_documents"] == 2
    assert dashboard["automation_rate"] == 0.5
    assert dashboard["blocked_count"] == 1
    assert dashboard["estimated_minutes_saved"] == 8
    assert dashboard["category_spend"]["办公/云服务"] == 109.0


def test_dashboard_agent_success_rate_uses_only_agent_handled_documents():
    documents = [
        {
            "id": "doc-success",
            "status": "ready",
            "policy_status": "pass",
            "processing_stage": "auto_ready",
            "fields": {"category": "办公/云服务", "total_amount": 109.0},
        },
        {
            "id": "doc-review",
            "status": "needs_review",
            "policy_status": "warning",
            "processing_stage": "needs_human_review",
            "fields": {"category": "餐饮", "total_amount": 42.5},
        },
        {
            "id": "doc-manual",
            "status": "ready",
            "policy_status": "unchecked",
            "processing_stage": "extracted",
            "fields": {"category": "差旅", "total_amount": 300.0},
        },
    ]

    dashboard = build_dashboard(
        documents,
        expense_records=[],
        audit_events=[],
        agent_document_ids={"doc-success", "doc-review"},
    )

    assert dashboard["agent_handled_count"] == 2
    assert dashboard["agent_success_count"] == 1
    assert dashboard["agent_success_rate"] == 0.5


def test_dashboard_agent_success_rate_is_none_without_agent_runs():
    dashboard = build_dashboard([], expense_records=[], audit_events=[], agent_document_ids=set())

    assert dashboard["agent_handled_count"] == 0
    assert dashboard["agent_success_count"] == 0
    assert dashboard["agent_success_rate"] is None
