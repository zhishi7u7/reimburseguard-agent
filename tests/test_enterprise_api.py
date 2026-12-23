from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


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


def test_seed_transactions_match_policy_dashboard_and_audit(tmp_path):
    client = build_client(tmp_path)

    seed = client.post("/api/transactions/seed")
    assert seed.status_code == 201
    assert any(tx["merchant"] == "上海智造科技有限公司" for tx in seed.json())
    assert any(tx["merchant"] == "北京智联云服务有限公司" for tx in seed.json())

    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    match_response = client.post(f"/api/documents/{created['id']}/match")
    assert match_response.status_code == 200
    match_payload = match_response.json()
    assert match_payload["matched"] is True
    assert match_payload["transaction"]["merchant"] == "上海智造科技有限公司"

    policy_response = client.post(f"/api/documents/{created['id']}/policy-check")
    assert policy_response.status_code == 200
    policy_payload = policy_response.json()
    assert policy_payload["status"] == "pass"

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["matched_transaction_id"] == match_payload["transaction"]["id"]
    assert document["reimbursement_mode"] == "corporate"
    assert document["reimbursement_mode_source"] == "auto"
    assert document["policy_status"] == "pass"
    assert document["processing_stage"] == "auto_ready"
    assert document["field_confidence"]["seller_name"] >= 0.7

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    assert [event["event_type"] for event in audit] == [
        "document_uploaded",
        "ocr_completed",
        "extraction_completed",
        "transaction_matched",
        "reimbursement_mode_updated",
        "policy_checked",
    ]

    dashboard = client.get("/api/dashboard").json()
    assert dashboard["total_documents"] == 1
    assert dashboard["auto_ready_count"] == 1
    assert dashboard["category_spend"]["办公/云服务"] == 109.0


def test_demo_inbox_and_batch_upload_create_reviewable_documents(tmp_path):
    client = build_client(tmp_path)

    inbox_response = client.post("/api/intake/inbox")
    assert inbox_response.status_code == 201
    inbox_docs = inbox_response.json()["documents"]
    assert len(inbox_docs) >= 3
    assert any(doc["source_channel"] == "inbox_intake" for doc in inbox_docs)
    assert all(doc["status"] == "uploaded" for doc in inbox_docs)
    assert all(doc["extraction_source"] == "ocr_ready" for doc in inbox_docs)
    assert all(doc["field_confidence"] == {} for doc in inbox_docs)

    cloud_doc = next(doc for doc in inbox_docs if "cloud_service" in doc["filename"])
    client.post(f"/api/documents/{cloud_doc['id']}/agent-run")
    read_cloud_doc = client.get(f"/api/documents/{cloud_doc['id']}").json()
    assert read_cloud_doc["fields"]["seller_name"] == "北京智联云服务有限公司"

    batch_response = client.post(
        "/api/documents/batch",
        files=[
            ("files", ("invoice-a.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")),
            (
                "files",
                (
                    "receipt-b.txt",
                    "城南咖啡小票\n商户名称: 城南咖啡\n消费日期: 2026-06-29\n合计: ￥42.50".encode(
                        "utf-8"
                    ),
                    "text/plain",
                ),
            ),
        ],
    )

    assert batch_response.status_code == 201
    payload = batch_response.json()
    assert len(payload["documents"]) == 2
    assert all(doc["field_confidence"] == {} for doc in payload["documents"])
    assert all(doc["processing_stage"] == "uploaded" for doc in payload["documents"])
    assert client.get("/api/dashboard").json()["total_documents"] >= 4


def test_policy_blocked_document_cannot_be_auto_submitted(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    client.post(f"/api/documents/{created['id']}/agent-run")

    patched = client.patch(
        f"/api/documents/{created['id']}",
        json={"fields": {"total_amount": 3000.0, "subtotal_amount": 2991.0, "tax_amount": 9.0}},
    )
    assert patched.status_code == 200

    policy_response = client.post(f"/api/documents/{created['id']}/policy-check")
    assert policy_response.json()["status"] == "blocked"

    submit_response = client.post(f"/api/documents/{created['id']}/submit")
    assert submit_response.status_code == 409
    assert "政策拦截" in submit_response.text
