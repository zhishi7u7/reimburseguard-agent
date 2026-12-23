from pathlib import Path

from app.extraction import fallback_extract_fields
from app.ocr import extract_text_from_file


FIXTURE_DIR = Path("samples/realistic")


def test_realistic_fixture_pack_contains_business_artifacts():
    expected = [
        FIXTURE_DIR / "receipts" / "2026-06-28_cloud_service_invoice.pdf",
        FIXTURE_DIR / "receipts" / "2026-06-28_cloud_service_invoice.txt",
        FIXTURE_DIR / "receipts" / "2026-06-29_ride_receipt.png",
        FIXTURE_DIR / "receipts" / "2026-06-30_business_meal_receipt.png",
        FIXTURE_DIR / "receipts" / "2026-07-01_hotel_statement.pdf",
        FIXTURE_DIR / "transactions" / "corporate_card_statement_2026-06.csv",
        FIXTURE_DIR / "inbox" / "expense_intake_2026-07-02.jsonl",
        FIXTURE_DIR / "expected_outcomes.json",
    ]

    missing = [path for path in expected if not path.exists()]

    assert missing == []


def test_realistic_pdf_text_is_extractable_and_parseable():
    invoice = FIXTURE_DIR / "receipts" / "2026-06-28_cloud_service_invoice.pdf"

    ocr_result = extract_text_from_file(invoice)
    fields = fallback_extract_fields(ocr_result["text"])

    assert ocr_result["engine"] == "pypdf"
    assert fields["seller_name"] == "北京智联云服务有限公司"
    assert fields["issue_date"] == "2026-06-28"
    assert fields["total_amount"] == 1180.0
    assert fields["category"] == "办公/云服务"


def test_realistic_text_receipt_maps_to_expected_policy_scenario():
    receipt_text = (FIXTURE_DIR / "receipts" / "2026-07-01_hotel_statement.txt").read_text(
        encoding="utf-8"
    )

    fields = fallback_extract_fields(receipt_text)

    assert fields["seller_name"] == "杭城悦庭酒店管理有限公司"
    assert fields["total_amount"] == 2388.0
    assert fields["category"] == "差旅住宿"
