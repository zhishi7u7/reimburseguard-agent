from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


SAMPLE_TEXT = """
增值税电子普通发票
发票代码: 044002100111
发票号码: 12345678
开票日期: 2026年06月30日
销售方名称: 上海智造科技有限公司
购买方名称: 智票科技工作室
纳税人识别号: 91310000MA1TEST88X
金额 ￥100.00
税额 ￥9.00
价税合计 ￥109.00
项目名称: 云服务费
"""


def build_client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    return TestClient(app)


def test_upload_document_queues_file_and_agent_read_populates_review_page(tmp_path):
    client = build_client(tmp_path)

    response = client.post(
        "/api/documents",
        files={"file": ("sample_invoice.txt", SAMPLE_TEXT.encode("utf-8"), "text/plain")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["ocr_text"].startswith("增值税电子普通发票")
    assert payload["extraction_source"] == "ocr_ready"
    assert payload["status"] == "uploaded"
    assert payload["processing_stage"] == "uploaded"
    assert payload["fields"]["seller_name"] == ""
    assert payload["fields"]["total_amount"] is None
    assert payload["validation"]["valid"] is True

    page = client.get(f"/documents/{payload['id']}")
    client.post(f"/api/documents/{payload['id']}/agent-run")
    detail = client.get(f"/api/documents/{payload['id']}")

    assert page.status_code == 200
    assert '<div id="root">' in page.text
    assert detail.status_code == 200
    assert detail.json()["fields"]["seller_name"] == "上海智造科技有限公司"
    assert detail.json()["ocr_text"].startswith("增值税电子普通发票")

    original = client.get(f"/api/documents/{payload['id']}/original")
    assert original.status_code == 200
    assert original.content == SAMPLE_TEXT.encode("utf-8")


def test_original_document_endpoint_returns_404_for_missing_document(tmp_path):
    client = build_client(tmp_path)

    response = client.get("/api/documents/not-found/original")

    assert response.status_code == 404


def test_patch_document_revalidates_fields(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("sample_invoice.txt", SAMPLE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    client.post(f"/api/documents/{created['id']}/agent-run")

    response = client.patch(
        f"/api/documents/{created['id']}",
        json={"fields": {"total_amount": 120.0, "category": ""}},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["fields"]["total_amount"] == 120.0
    assert payload["validation"]["valid"] is False
    assert "金额与税额之和不等于价税合计" in payload["validation"]["errors"]
    assert "消费类别缺失" in payload["validation"]["warnings"]


def test_expense_form_submission_persists_record(tmp_path):
    client = build_client(tmp_path)

    response = client.post(
        "/expense/submit",
        data={
            "document_id": "manual-doc",
            "document_type": "发票",
            "seller_name": "上海智造科技有限公司",
            "invoice_code": "044002100111",
            "invoice_number": "12345678",
            "issue_date": "2026-06-30",
            "buyer_name": "智票科技工作室",
            "buyer_tax_id": "91310000MA1TEST88X",
            "subtotal_amount": "100.00",
            "tax_amount": "9.00",
            "total_amount": "109.00",
            "category": "办公/云服务",
            "payment_method": "公司转账",
            "line_items": "云服务费 109.00",
            "notes": "自动化测试",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303

    records = client.get("/api/expense-records").json()
    assert records[0]["seller_name"] == "上海智造科技有限公司"
    assert records[0]["total_amount"] == 109.0
