from app.schemas import normalize_fields
from app.validation import detect_duplicate, validate_invoice_fields


def test_validate_invoice_fields_accepts_balanced_amounts():
    fields = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "12345678",
        "issue_date": "2026-06-30",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
    }

    result = validate_invoice_fields(fields)

    assert result["valid"] is True
    assert result["errors"] == []


def test_validate_invoice_fields_reports_missing_and_mismatched_values():
    fields = {
        "document_type": "发票",
        "seller_name": "",
        "invoice_number": "",
        "issue_date": "2026/06/30",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 120.0,
        "category": "",
    }

    result = validate_invoice_fields(fields)

    assert result["valid"] is False
    assert "销售方/商户名称缺失" in result["errors"]
    assert "发票号码缺失" in result["warnings"]
    assert "日期格式需为 YYYY-MM-DD" in result["errors"]
    assert "金额与税额之和不等于价税合计" in result["errors"]
    assert "消费类别缺失" in result["warnings"]


def test_specific_invoice_type_is_canonicalized_and_missing_number_still_warns():
    fields = normalize_fields(
        {
            "document_type": "增值税电子普通发票",
            "seller_name": "上海智造科技有限公司",
            "invoice_number": "",
            "issue_date": "2026-12-14",
            "total_amount": 109.0,
            "category": "办公/云服务",
        }
    )

    result = validate_invoice_fields(fields)

    assert fields["document_type"] == "发票"
    assert "发票号码缺失" in result["warnings"]


def test_normalize_fields_canonicalizes_document_type_families():
    assert normalize_fields({"document_type": "增值税电子普通发票"})["document_type"] == "发票"
    assert normalize_fields({"document_type": "餐饮小票"})["document_type"] == "小票"
    assert normalize_fields({"document_type": "电子收据"})["document_type"] == "收据"
    assert normalize_fields({"document_type": "行程单"})["document_type"] == "行程单"


def test_detect_duplicate_uses_invoice_number_or_file_hash():
    existing = [
        {"id": "doc-1", "invoice_number": "12345678", "file_sha256": "aaa"},
        {"id": "doc-2", "invoice_number": "87654321", "file_sha256": "bbb"},
    ]

    by_number = detect_duplicate(
        {"invoice_number": "12345678", "file_sha256": "ccc"}, existing
    )
    by_hash = detect_duplicate({"invoice_number": "", "file_sha256": "bbb"}, existing)
    unique = detect_duplicate({"invoice_number": "99999999", "file_sha256": "ccc"}, existing)

    assert by_number == "doc-1"
    assert by_hash == "doc-2"
    assert unique is None
