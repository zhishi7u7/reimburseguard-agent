import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.agent import AgentPlan, LoopResult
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

HOTEL_TEXT = """
住宿结算单
凭证编号: HTL-20260701-2207
发票代码: DZ202604011786
发票号码: ZY202607010027
开票日期: 2026年07月01日
销售方名称: 杭城悦庭酒店管理有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 酒店住宿费
金额 ￥2252.83
税额 ￥135.17
价税合计 ￥2388.00
支付方式: 企业卡
"""

PERSONAL_MEAL_TEXT = """
餐饮小票
商户名称: 城南咖啡
消费日期: 2026年07月02日
项目: 客户沟通咖啡
支付方式: 个人微信
合计: ￥58.00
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


def build_llm_client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="sk-test",
    )
    return TestClient(app)


def build_automation_client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=True,
        app_base_url="http://testserver",
        llm_api_key="",
    )
    return TestClient(app)


def test_agent_run_executes_safe_tools_and_waits_for_confirmation(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(f"/api/documents/{created['id']}/agent-run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "waiting_confirmation"
    assert payload["plan"]["human_confirmation_required"] is True
    assert [step["tool_name"] for step in payload["steps"]] == [
        "match_transaction",
        "policy_check",
        "prepare_browser_submission",
        "submit_expense_form",
    ]
    assert payload["steps"][-1]["status"] == "pending_confirmation"

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["matched_transaction_id"] == "tx-cloud-109"
    assert document["policy_status"] == "pass"

    runs = client.get(f"/api/documents/{created['id']}/agent-runs").json()
    assert runs[0]["id"] == payload["run_id"]
    assert runs[0]["steps"][-1]["status"] == "pending_confirmation"
    assert client.app.state.storage.document_ids_with_agent_runs() == {created["id"]}


def test_policy_exception_allows_amount_limit_document_to_continue_to_submit_confirmation(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("hotel.txt", HOTEL_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    first_run = client.post(f"/api/documents/{created['id']}/agent-run")

    assert first_run.status_code == 200
    assert first_run.json()["status"] == "blocked"
    blocked_document = client.get(f"/api/documents/{created['id']}").json()
    assert blocked_document["matched_transaction_id"] == "TX20260701002"
    assert blocked_document["policy_status"] == "blocked"
    assert "单笔金额超过 2000.00 元" in blocked_document["policy_result"]["blockers"]

    exception = client.post(
        f"/api/documents/{created['id']}/policy-exception",
        json={"reason": "客户临时改签导致住宿超标，部门负责人已线下确认"},
    )

    assert exception.status_code == 200
    exception_document = exception.json()
    assert exception_document["policy_status"] == "warning"
    assert exception_document["policy_result"]["blockers"] == []
    assert exception_document["policy_result"]["approved_exceptions"][0]["rule"] == "amount_limit"
    assert "客户临时改签" in "\n".join(exception_document["policy_result"]["explanations"])

    second_run = client.post(f"/api/documents/{created['id']}/agent-run")

    assert second_run.status_code == 200
    payload = second_run.json()
    assert payload["status"] == "waiting_confirmation"
    assert payload["steps"][-1]["tool_name"] == "submit_expense_form"
    assert payload["steps"][-1]["status"] == "pending_confirmation"


def test_match_auto_sets_corporate_or_personal_reimbursement_mode(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    corporate = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    personal = client.post(
        "/api/documents",
        files={"file": ("meal.txt", PERSONAL_MEAL_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    client.post(f"/api/documents/{corporate['id']}/match")
    client.post(f"/api/documents/{personal['id']}/match")

    corporate_document = client.get(f"/api/documents/{corporate['id']}").json()
    personal_document = client.get(f"/api/documents/{personal['id']}").json()
    assert corporate_document["reimbursement_mode"] == "corporate"
    assert corporate_document["reimbursement_mode_source"] == "auto"
    assert personal_document["reimbursement_mode"] == "personal"
    assert personal_document["reimbursement_mode_source"] == "auto"


def test_personal_reimbursement_requires_payment_info_then_reaches_submit_confirmation(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("meal.txt", PERSONAL_MEAL_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    first_run = client.post(f"/api/documents/{created['id']}/agent-run")

    assert first_run.status_code == 200
    assert first_run.json()["status"] == "blocked"
    blocked_document = client.get(f"/api/documents/{created['id']}").json()
    assert blocked_document["reimbursement_mode"] == "personal"
    assert "个人垫付需填写报销人与收款账户信息" in blocked_document["policy_result"]["blockers"]

    updated = client.post(
        f"/api/documents/{created['id']}/reimbursement",
        json={
            "mode": "personal",
            "info": {
                "reimburser_name": "陈晨",
                "payee_account": "6222000011112222",
                "payee_bank": "招商银行",
            },
        },
    )

    assert updated.status_code == 200
    updated_document = updated.json()
    assert updated_document["reimbursement_mode"] == "personal"
    assert updated_document["reimbursement_mode_source"] == "manual"
    assert updated_document["policy_status"] == "pass"
    assert updated_document["reimbursement_info"]["reimburser_name"] == "陈晨"

    second_run = client.post(f"/api/documents/{created['id']}/agent-run")

    assert second_run.status_code == 200
    payload = second_run.json()
    assert payload["status"] == "waiting_confirmation"
    assert payload["steps"][-1]["tool_name"] == "submit_expense_form"
    assert payload["steps"][-1]["status"] == "pending_confirmation"


def test_personal_reimbursement_info_partial_update_preserves_existing_fields(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("meal.txt", PERSONAL_MEAL_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    client.post(
        f"/api/documents/{created['id']}/reimbursement",
        json={
            "mode": "personal",
            "info": {
                "reimburser_name": "陈晨",
                "payee_account": "6222000011112222",
                "payee_bank": "招商银行",
            },
        },
    )
    updated = client.post(
        f"/api/documents/{created['id']}/reimbursement",
        json={"info": {"reimburser_name": "陈晨-已核对"}},
    )

    assert updated.status_code == 200
    info = updated.json()["reimbursement_info"]
    assert info["reimburser_name"] == "陈晨-已核对"
    assert info["payee_account"] == "6222000011112222"
    assert info["payee_bank"] == "招商银行"


def test_llm_run_adds_controlled_submit_when_model_stops_after_prepare(tmp_path, monkeypatch):
    def fake_react_loop_stream(self, context, executor):
        for tool_name in ["match_transaction", "policy_check", "prepare_browser_submission"]:
            executor({"tool_name": tool_name, "arguments": {}})
        yield {
            "type": "result",
            "result": LoopResult(
                plan=AgentPlan(
                    goal="安全动作链已完成",
                    observations=["模型完成了匹配、政策校验和提交准备，但没有主动调用提交工具"],
                    risk_level="low",
                    next_actions=[],
                    human_confirmation_required=False,
                    public_rationale="票据已满足提交条件。",
                    source="deepseek-react-final",
                )
            ),
        }

    monkeypatch.setattr("app.agent.ExpenseAgent.run_react_loop_stream", fake_react_loop_stream)
    client = build_llm_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(f"/api/documents/{created['id']}/agent-run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "waiting_confirmation"
    assert payload["steps"][-1]["tool_name"] == "submit_expense_form"
    assert payload["steps"][-1]["status"] == "pending_confirmation"
    assert payload["plan"]["human_confirmation_required"] is True


def test_agent_run_accepts_user_message_and_records_audit(tmp_path, monkeypatch):
    captured = {}

    def fake_react_loop_stream(self, context, executor):
        captured["instruction"] = context.get("user_instruction")
        yield {
            "type": "result",
            "result": LoopResult(
                plan=AgentPlan(
                    goal="根据用户补充指令复核票据",
                    observations=[context.get("user_instruction") or ""],
                    risk_level="medium",
                    next_actions=[],
                    human_confirmation_required=False,
                    public_rationale="已收到用户补充指令。",
                    source="deepseek-react-final",
                )
            ),
        }

    monkeypatch.setattr("app.agent.ExpenseAgent.run_react_loop_stream", fake_react_loop_stream)
    client = build_llm_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-run",
        json={"message": "请重点核对金额和企业卡流水"},
    )

    assert response.status_code == 200
    assert captured["instruction"] == "请重点核对金额和企业卡流水"
    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    event = next(item for item in audit if item["event_type"] == "agent_user_instruction")
    assert event["detail"]["message"] == "请重点核对金额和企业卡流水"


def test_agent_confirm_executes_pending_submit_in_test_mode(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-confirm",
        json={"run_id": run["run_id"]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert "模拟提交成功" in payload["log"][0]

    automation_runs = client.get(f"/api/documents/{created['id']}/automation-runs").json()
    assert len(automation_runs) == 1
    assert automation_runs[0]["success"] == 1
    assert "模拟提交成功" in automation_runs[0]["log"]

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["status"] == "submitted"
    assert document["processing_stage"] == "submitted"

    runs = client.get(f"/api/documents/{created['id']}/agent-runs").json()
    assert runs[0]["status"] == "confirmed_test_mode"
    assert runs[0]["confirmed_at"]


def test_agent_confirm_runs_browser_submission_in_threadpool_when_automation_enabled(tmp_path, monkeypatch):
    calls = []
    threadpool_calls = []

    def fake_submit(base_url, payload, screenshot_path):
        calls.append({"base_url": base_url, "payload": payload, "screenshot_path": screenshot_path})
        return {
            "success": True,
            "log": ["mock browser submitted"],
            "started_at": "2026-07-09T10:00:00",
            "completed_at": "2026-07-09T10:00:01",
            "screenshot_path": str(screenshot_path),
        }

    async def fake_run_in_threadpool(func, *args, **kwargs):
        threadpool_calls.append(func.__name__)
        return func(*args, **kwargs)

    monkeypatch.setattr("app.main.submit_expense_with_browser", fake_submit)
    monkeypatch.setattr("app.main.run_in_threadpool", fake_run_in_threadpool)
    client = build_automation_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-confirm",
        json={"run_id": run["run_id"]},
    )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert threadpool_calls == ["perform_browser_submission"]
    assert len(calls) == 1
    assert calls[0]["payload"]["document_id"] == created["id"]
    runs = client.get(f"/api/documents/{created['id']}/agent-runs").json()
    assert runs[0]["status"] == "submitted"


def test_agent_confirm_records_simulated_submission_when_browser_is_unavailable(tmp_path, monkeypatch):
    def fake_submit(base_url, payload, screenshot_path):
        raise RuntimeError("Executable doesn't exist at C:/ms-playwright/chromium. Please run playwright install")

    monkeypatch.setattr("app.main.submit_expense_with_browser", fake_submit)
    client = build_automation_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-confirm",
        json={"run_id": run["run_id"]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert "模拟提交成功" in payload["log"][0]
    assert "浏览器不可用" in "\n".join(payload["log"])

    automation_runs = client.get(f"/api/documents/{created['id']}/automation-runs").json()
    assert automation_runs[0]["success"] == 1
    assert "浏览器不可用" in automation_runs[0]["log"]

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["status"] == "submitted"


def test_agent_confirm_records_real_browser_failure_without_marking_submitted(tmp_path, monkeypatch):
    def fake_submit(base_url, payload, screenshot_path):
        raise RuntimeError("remote expense form returned HTTP 500")

    monkeypatch.setattr("app.main.submit_expense_with_browser", fake_submit)
    client = build_automation_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-confirm",
        json={"run_id": run["run_id"]},
    )

    assert response.status_code == 500
    automation_runs = client.get(f"/api/documents/{created['id']}/automation-runs").json()
    assert automation_runs[0]["success"] == 0
    assert "HTTP 500" in automation_runs[0]["log"]

    document = client.get(f"/api/documents/{created['id']}").json()
    assert document["status"] != "submitted"


def test_agent_run_routes_incomplete_receipt_to_human_review(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("receipt.txt", "小票\n合计: ￥42.50".encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(f"/api/documents/{created['id']}/agent-run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "needs_human_review"
    assert [step["tool_name"] for step in payload["steps"]] == ["request_human_review"]
    assert payload["steps"][0]["status"] == "completed"


def test_agent_confirm_rejects_unknown_or_unconfirmed_run(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-confirm",
        json={"run_id": "missing-run"},
    )

    assert response.status_code == 404


def test_agent_run_stream_emits_progress_events_matching_sync_endpoint(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(f"/api/documents/{created['id']}/agent-run-stream")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse_events(response.text)

    assert events[0]["type"] == "tool_call_started"
    assert events[0]["tool_name"] == "extract_fields"
    assert events[1]["type"] == "tool_call_finished"
    assert events[1]["tool_name"] == "extract_fields"
    assert events[1]["status"] == "completed"
    assert any(event["type"] == "plan_ready" for event in events)
    tool_call_sequence = [
        (evt["tool_name"], evt["status"])
        for evt in events
        if evt["type"] == "tool_call_finished"
    ]
    assert tool_call_sequence == [
        ("extract_fields", "completed"),
        ("match_transaction", "completed"),
        ("policy_check", "completed"),
        ("prepare_browser_submission", "completed"),
        ("submit_expense_form", "pending_confirmation"),
    ]

    done_event = events[-1]
    assert done_event["type"] == "done"
    assert done_event["status"] == "waiting_confirmation"
    assert done_event["plan"]["human_confirmation_required"] is True
    assert [step["tool_name"] for step in done_event["steps"]] == [
        "match_transaction",
        "policy_check",
        "prepare_browser_submission",
        "submit_expense_form",
    ]


def test_agent_run_stream_events_include_display_name_and_summary(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    response = client.post(f"/api/documents/{created['id']}/agent-run-stream")
    events = parse_sse_events(response.text)

    finished = [evt for evt in events if evt["type"] == "tool_call_finished"]
    assert finished, "should emit tool_call_finished events"
    for evt in finished:
        assert evt.get("display_name"), f"missing display_name in {evt}"
        assert evt.get("summary"), f"missing summary in {evt}"
    match_event = next(evt for evt in finished if evt["tool_name"] == "match_transaction")
    assert match_event["display_name"] == "匹配企业卡交易"


def test_agent_reject_records_audit_and_reverts_status(tmp_path):
    client = build_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-reject",
        json={"run_id": run["run_id"], "reason": "金额与实际不符"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "needs_human_review"
    assert payload["reason"] == "金额与实际不符"

    runs = client.get(f"/api/documents/{created['id']}/agent-runs").json()
    assert runs[0]["status"] == "needs_human_review"
    assert not runs[0]["confirmed_at"]
    # 驳回后不应产生提交记录
    assert runs[0]["steps"][-1]["status"] == "blocked"

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    assert any(event["event_type"] == "agent_confirmation_rejected" for event in audit)


def test_agent_reject_requires_waiting_confirmation(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("receipt.txt", "小票\n合计: ￥42.50".encode("utf-8"), "text/plain")},
    ).json()
    run = client.post(f"/api/documents/{created['id']}/agent-run").json()

    response = client.post(
        f"/api/documents/{created['id']}/agent-reject",
        json={"run_id": run["run_id"], "reason": "测试"},
    )

    assert response.status_code == 409


def test_agent_run_stream_emits_error_event_for_missing_document(tmp_path):
    client = build_client(tmp_path)

    response = client.post("/api/documents/missing-doc/agent-run-stream")

    assert response.status_code == 200
    events = parse_sse_events(response.text)
    assert events == [{"type": "error", "detail": "Document not found"}]


def test_agent_fallback_sanitizes_user_visible_plan_and_stream(tmp_path, monkeypatch):
    raw_reason = "Error code: 401 - Authentication Fails, Your api key: ****4000 is invalid"

    def fake_react_loop_stream(self, context, executor):
        yield {
            "type": "result",
            "result": LoopResult(
                plan=AgentPlan(
                    goal="unused",
                    observations=[],
                    risk_level="medium",
                    next_actions=[],
                    human_confirmation_required=False,
                    public_rationale="unused",
                ),
                fallback=True,
                fallback_reason=raw_reason,
            ),
        }

    monkeypatch.setattr("app.agent.ExpenseAgent.run_react_loop_stream", fake_react_loop_stream)
    client = build_llm_client(tmp_path)
    client.post("/api/transactions/seed")
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", INVOICE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    sync_response = client.post(f"/api/documents/{created['id']}/agent-run")
    stream_response = client.post(f"/api/documents/{created['id']}/agent-run-stream")

    assert sync_response.status_code == 200
    assert stream_response.status_code == 200

    payload = sync_response.json()
    events = parse_sse_events(stream_response.text)
    combined = json.dumps(payload, ensure_ascii=False) + json.dumps(events, ensure_ascii=False)
    assert "AI 服务暂时不可用" in payload["plan"]["public_rationale"]
    assert any(event.get("message") == payload["plan"]["public_rationale"] for event in events)
    assert "Authentication" not in combined
    assert "****4000" not in combined
    assert "Error code" not in combined
