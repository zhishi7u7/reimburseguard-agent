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


def create_document(client: TestClient) -> dict:
    return client.post(
        "/api/documents",
        files={"file": ("invoice.txt", SAMPLE_TEXT.encode("utf-8"), "text/plain")},
    ).json()


def test_new_readonly_apis_support_spa_pages(tmp_path):
    client = build_client(tmp_path)
    created = create_document(client)

    documents = client.get("/api/documents")
    automation_runs = client.get(f"/api/documents/{created['id']}/automation-runs")
    action_plan = client.get(f"/api/documents/{created['id']}/action-plan")
    agent_config = client.get("/api/agent/config")

    assert documents.status_code == 200
    assert documents.json()[0]["id"] == created["id"]
    assert automation_runs.status_code == 200
    assert automation_runs.json() == []
    assert action_plan.status_code == 200
    assert "打开隔离浏览器中的报销表单" in action_plan.json()["steps"]
    assert agent_config.status_code == 200
    assert agent_config.json()["config"]["model"] == "deepseek-v4-pro"
    assert agent_config.json()["agent_config"]["model"] == "deepseek-v4-pro"
    assert agent_config.json()["agent_enabled"] is False


def test_recent_audit_api_returns_agent_activity_for_dashboard(tmp_path):
    client = build_client(tmp_path)
    created = create_document(client)
    storage = client.app.state.storage
    storage.record_audit_event(
        created["id"],
        "agent_tool_executed",
        "Agent 工具 match_transaction 状态：completed",
        {"tool_name": "match_transaction"},
    )

    response = client.get("/api/audit/recent")

    assert response.status_code == 200
    events = response.json()
    assert events[0]["document_id"] == created["id"]
    assert events[0]["document_filename"] == "invoice.txt"
    assert events[0]["agent_sentence"] == "Agent 刚刚处理了 invoice.txt：Agent 工具 match_transaction 状态：completed"


def test_spa_routes_return_shell_but_expense_form_stays_server_rendered(tmp_path):
    client = build_client(tmp_path)
    created = create_document(client)

    home = client.get("/")
    review = client.get(f"/documents/{created['id']}")
    unknown = client.get("/workflow/queue")
    expense_form = client.get("/expense/new")

    assert home.status_code == 200
    assert '<div id="root">' in home.text
    assert review.status_code == 200
    assert '<div id="root">' in review.text
    assert unknown.status_code == 200
    assert '<div id="root">' in unknown.text
    assert expense_form.status_code == 200
    assert '<form' in expense_form.text
    assert 'name="seller_name"' in expense_form.text


def test_screenshot_artifacts_are_served_from_dedicated_route(tmp_path):
    client = build_client(tmp_path)
    screenshot = tmp_path / "screenshots" / "proof.txt"
    screenshot.write_text("browser evidence", encoding="utf-8")

    response = client.get("/screenshots/proof.txt")

    assert response.status_code == 200
    assert response.text == "browser evidence"


def test_unknown_api_posts_return_clean_404_instead_of_405(tmp_path):
    client = build_client(tmp_path)

    response = client.post("/api/not-a-real-feature")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}


def test_demo_reset_clears_documents_and_runs_but_keeps_transactions(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    first = create_document(client)
    second = create_document(client)
    client.post(f"/api/documents/{first['id']}/agent-run")
    client.post(f"/api/documents/{second['id']}/agent-run")
    storage = client.app.state.storage
    storage.record_audit_event(first["id"], "agent_tool_executed", "测试审计", {})
    storage.record_automation_run(first["id"], {"success": False, "log": ["x"]}, tmp_path / "screenshots" / "x.png")

    before_reset = client.get(f"/api/documents/{second['id']}").json()
    assert before_reset["duplicate_of"] == first["id"]

    response = client.post("/api/demo/reset")

    assert response.status_code == 200
    payload = response.json()
    assert payload["deleted"]["documents"] == 2
    assert client.get("/api/documents").json() == []
    assert client.get("/api/transactions").json()

    created_after_reset = create_document(client)
    assert created_after_reset["duplicate_of"] is None


def test_confirm_not_duplicate_clears_duplicate_state_and_records_audit(tmp_path):
    client = build_client(tmp_path)
    first = create_document(client)
    duplicate = create_document(client)
    client.post(f"/api/documents/{first['id']}/agent-run")
    client.post(f"/api/documents/{duplicate['id']}/agent-run")

    before = client.get(f"/api/documents/{duplicate['id']}").json()
    assert before["duplicate_of"] == first["id"]

    response = client.post(f"/api/documents/{duplicate['id']}/confirm-not-duplicate")

    assert response.status_code == 200
    payload = response.json()
    assert payload["duplicate_of"] is None
    assert not any("重复" in warning for warning in payload["validation"]["warnings"])

    audit = client.get(f"/api/documents/{duplicate['id']}/audit").json()
    assert any(event["event_type"] == "duplicate_confirmed_false_positive" for event in audit)


def test_human_review_action_endpoints_record_real_audit_trail(tmp_path):
    client = build_client(tmp_path)
    created = create_document(client)

    escalate = client.post(f"/api/documents/{created['id']}/escalate-policy")
    exception = client.post(
        f"/api/documents/{created['id']}/policy-exception",
        json={"reason": "客户现场临时住宿，申请例外审批"},
    )
    abandon = client.post(f"/api/documents/{created['id']}/abandon-review")

    assert escalate.status_code == 200
    assert escalate.json()["processing_stage"] == "needs_human_review"
    assert "转交审批" in escalate.json()["policy_result"]["explanations"]

    assert exception.status_code == 200
    assert "客户现场临时住宿" in "\n".join(exception.json()["policy_result"]["explanations"])

    assert abandon.status_code == 200
    assert abandon.json()["status"] == "abandoned"
    assert abandon.json()["processing_stage"] == "abandoned"

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    event_types = [event["event_type"] for event in audit]
    assert "policy_escalated_for_review" in event_types
    assert "policy_exception_explained" in event_types
    assert "review_abandoned" in event_types
