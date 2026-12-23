import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def parse_sse_events(text: str) -> list[dict]:
    events = []
    for chunk in text.split("\n\n"):
        chunk = chunk.strip()
        if not chunk:
            continue
        assert chunk.startswith("data: ")
        events.append(json.loads(chunk[len("data: "):]))
    return events


INVOICE_TEXT = """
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


def upload_invoice(client: TestClient, name: str = "invoice.txt") -> dict:
    return client.post(
        "/api/documents",
        files={"file": (name, INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()


def test_upload_extracts_ocr_but_leaves_field_understanding_to_agent(tmp_path):
    client = build_client(tmp_path)

    created = upload_invoice(client)

    assert created["status"] == "uploaded"
    assert created["processing_stage"] == "uploaded"
    assert "销售方名称: 上海智造科技有限公司" in created["ocr_text"]
    assert created["extraction_source"] == "ocr_ready"
    assert created["fields"]["seller_name"] == ""
    assert created["fields"]["total_amount"] is None
    assert created["validation"] == {"valid": True, "errors": [], "warnings": []}
    assert created["field_confidence"] == {}

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    assert [event["event_type"] for event in audit] == ["document_uploaded", "ocr_completed"]


def test_agent_stream_understands_uploaded_ocr_before_matching_and_policy(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = upload_invoice(client)

    response = client.post(f"/api/documents/{created['id']}/agent-run-stream")

    assert response.status_code == 200
    events = parse_sse_events(response.text)
    assert events[0]["type"] == "tool_call_started"
    assert events[0]["tool_name"] == "extract_fields"
    assert events[1]["type"] == "tool_call_finished"
    assert events[1]["tool_name"] == "extract_fields"
    assert events[1]["status"] == "completed"
    assert "字段理解" in events[1]["summary"]

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["ocr_text"]
    assert document["fields"]["seller_name"] == "上海智造科技有限公司"
    assert document["fields"]["total_amount"] == 109.0
    assert document["extraction_source"] != "pending"
    assert document["processing_stage"] in {"auto_ready", "submitted"}
    assert document["matched_transaction_id"] == "tx-cloud-109"
    assert document["policy_status"] == "pass"

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    assert "extraction_completed" in [event["event_type"] for event in audit]


def test_duplicate_is_detected_when_agent_reads_not_when_uploading(tmp_path):
    client = build_client(tmp_path)
    first = upload_invoice(client, "first.txt")
    duplicate = upload_invoice(client, "second.txt")

    assert first["duplicate_of"] is None
    assert duplicate["duplicate_of"] is None

    client.post(f"/api/documents/{first['id']}/agent-run")
    client.post(f"/api/documents/{duplicate['id']}/agent-run")
    reread_duplicate = client.get(f"/api/documents/{duplicate['id']}").json()

    assert reread_duplicate["duplicate_of"] == first["id"]
    assert reread_duplicate["processing_stage"] == "needs_human_review"


def test_original_document_is_served_inline_with_pdf_media_type(tmp_path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/documents",
        files={"file": ("invoice.pdf", b"%PDF-1.4\n%fake pdf bytes", "application/pdf")},
    )
    created = response.json()

    original = client.get(f"/api/documents/{created['id']}/original")

    assert original.status_code == 200
    assert original.headers["content-type"].startswith("application/pdf")
    assert original.headers["content-disposition"].startswith("inline")
