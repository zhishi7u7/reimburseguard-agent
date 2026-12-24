import io
import json
import time

from fastapi.testclient import TestClient

from app.finance import convert_amount, load_exchange_rates
from app.main import create_app
from app.policy_draft import build_policy_draft, diff_policies, parse_policy_document_with_rules
from app.risk import evaluate_risk


POLICY_TEXT = """
第一章 费用报销制度
第 3.2 条 单笔报销超过 3000 元须拦截。
第 4.1 条 一线城市 P5/P6 住宿超过 700 元/晚需拦截。
第 5.3 条 餐饮超过 400 元提醒补充事由。
第 6.1 条 超过 45 天提交的报销提醒。
第 7.1 条 重复报销必须拦截。
第 8.1 条 风险分达到 80 分必须转人工复核。
第 9.1 条 允许类别：餐饮、交通出行、办公/云服务、差旅住宿。
"""


def _app(tmp_path, **kwargs):
    return create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
        **kwargs,
    )


def _fields(**overrides):
    base = {
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_number": "V2-1001",
        "issue_date": "2026-12-10",
        "buyer_name": "杭州澄川智能科技有限公司",
        "buyer_tax_id": "91330100MA7ZP0000Q",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "currency": "CNY",
        "confidence": 0.95,
        "line_items": [{"name": "云服务费", "amount": 109.0}],
    }
    base.update(overrides)
    return base


def test_policy_document_fallback_parser_and_draft_diff():
    parsed = parse_policy_document_with_rules(POLICY_TEXT)
    types = {rule["type"] for rule in parsed["rules"]}
    assert {"amount_limit", "category_threshold", "duplicate_policy", "risk_threshold", "allowed_categories"} <= types
    single = next(rule for rule in parsed["rules"] if rule["rule_key"] == "single_amount_limit")
    assert single["condition"]["limit"] == 3000
    lodging = next(rule for rule in parsed["rules"] if rule["rule_key"] == "lodging_first_tier_p5_p6")
    assert lodging["condition"] == {"limit": 700, "per": "night"}

    base = {"id": "a", "name": "制度", "version": "1.0.0", "rules": parsed["rules"]}
    target = json.loads(json.dumps(base))
    target["version"] = "1.0.1"
    target["rules"][0]["condition"]["limit"] = 2500
    diff = diff_policies(base, target)
    assert diff["changed"]
    assert diff["target"]["version"] == "1.0.1"

    draft = build_policy_draft(POLICY_TEXT, filename="制度.md", settings=type("S", (), {"llm_api_key": ""})())
    assert draft["parser"] == "rules"
    assert draft["draft"] and len(draft["draft"]["rules"]) >= 5


def test_policy_draft_api_and_version_replay(tmp_path):
    with TestClient(_app(tmp_path)) as client:
        draft_resp = client.post(
            "/api/policies/draft-from-document",
            files={"file": ("policy.md", POLICY_TEXT.encode("utf-8"), "text/markdown")},
        )
        assert draft_resp.status_code == 200
        result = draft_resp.json()
        assert result["draft"]["rules"]
        created = client.post("/api/policies", json=result["draft"])
        assert created.status_code == 201
        target = created.json()
        assert target["status"] == "draft"

        active = next(item for item in client.get("/api/policies").json() if item["status"] == "active")
        # Create a second target with a stricter meal rule to guarantee impact.
        payload = {
            "name": "更严格餐饮政策",
            "version": "2.0.1",
            "effective_from": "2026-01-01",
            "effective_to": "2027-12-31",
            "rules": [
                {key: value for key, value in rule.items() if key not in {"id", "policy_id"}}
                for rule in active["rules"]
            ],
        }
        for rule in payload["rules"]:
            if rule["rule_key"] == "meal_category_threshold":
                rule["condition"]["threshold"] = 100
                rule["effect"] = "block"
        stricter = client.post("/api/policies", json=payload).json()
        diff_resp = client.get(f"/api/policies/{active['id']}/diff/{stricter['id']}")
        assert diff_resp.status_code == 200
        assert any(item["rule_key"] == "meal_category_threshold" for item in diff_resp.json()["changed"])
        replay = client.post(
            "/api/policies/replay",
            json={"base_policy_id": active["id"], "target_policy_id": stricter["id"], "scope": "eval_cases"},
        )
        assert replay.status_code == 200
        body = replay.json()
        assert body["total"] == 30
        assert body["changed_count"] > 0
        assert any(case["id"] == "normal_02" for case in body["changed_cases"])


def test_batch_upload_task_center_and_notifications(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        files = [
            ("files", ("a.txt", "餐饮小票\n商户名称: 城南咖啡\n消费日期: 2026-12-10\n合计: ￥58.00\n".encode(), "text/plain")),
            ("files", ("b.txt", "餐饮小票\n商户名称: 城南咖啡\n消费日期: 2026-12-11\n合计: ￥68.00\n".encode(), "text/plain")),
        ]
        resp = client.post("/api/tasks/batch-upload", files=files, data={"evaluation_date": "2026-12-20"})
        assert resp.status_code == 202
        task_id = resp.json()["id"]
        task = resp.json()
        for _ in range(100):
            task = client.get(f"/api/tasks/{task_id}").json()
            if task["status"] in {"completed", "partial", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert task["status"] == "completed"
        assert task["completed"] == 2 and task["failed"] == 0
        assert len(client.get("/api/documents").json()) == 2
        assert all(item["document_id"] for item in task["items"])
        notifications = client.get("/api/notifications").json()
        assert notifications["unread_count"] >= 1
        first = notifications["items"][0]
        marked = client.post(f"/api/notifications/{first['id']}/read")
        assert marked.status_code == 200
        assert marked.json()["unread_count"] == notifications["unread_count"] - 1
        read_all = client.post("/api/notifications/read-all")
        assert read_all.json()["unread_count"] == 0


def test_review_workflow_roles_appeal_resolve_and_audit_search(tmp_path):
    with TestClient(_app(tmp_path)) as client:
        created = client.post(
            "/api/documents",
            files={"file": ("meal.txt", "餐饮小票\n商户名称: 城南咖啡\n消费日期: 2026-12-10\n合计: ￥360.00\n".encode(), "text/plain")},
        ).json()
        doc_id = created["id"]
        # Employee cannot execute reviewer actions.
        denied = client.post(
            f"/api/documents/{doc_id}/review-actions",
            json={"action": "comment", "note": "员工尝试操作"},
            headers={"X-Actor-Role": "employee", "X-Actor-Name": "%E5%BC%A0%E4%B8%89"},
        )
        assert denied.status_code == 403
        headers = {"X-Actor-Role": "reviewer", "X-Actor-Name": "%E8%B4%A2%E5%8A%A1%E7%8E%8B%E5%AE%A1%E6%A0%B8"}
        claimed = client.post(f"/api/documents/{doc_id}/review-actions", json={"action": "claim"}, headers=headers)
        assert claimed.status_code == 200
        assert claimed.json()["document"]["assigned_to"] == "财务王审核"
        assigned = client.post(
            f"/api/documents/{doc_id}/review-actions",
            json={"action": "assign", "assignee": "李复核", "note": "请复核"},
            headers=headers,
        )
        assert assigned.status_code == 200
        assert assigned.json()["document"]["review_status"] == "assigned"
        commented = client.post(
            f"/api/documents/{doc_id}/review-actions",
            json={"action": "comment", "note": "请核对原件"},
            headers=headers,
        )
        assert commented.status_code == 200
        templates = client.get("/api/review/templates").json()
        assert any(item["id"] == "policy" for item in templates)

        appeal = client.post(
            f"/api/documents/{doc_id}/appeals",
            json={"reason": "客户接待必要支出，请复核"},
            headers={"X-Actor-Role": "employee", "X-Actor-Name": "%E5%BC%A0%E4%B8%89"},
        )
        assert appeal.status_code == 201
        appeal_id = appeal.json()["id"]
        assert client.get(f"/api/documents/{doc_id}").json()["review_status"] == "appealing"
        employee_resolve = client.post(
            f"/api/appeals/{appeal_id}/resolve",
            json={"status": "approved", "resolution": "员工不能审批"},
            headers={"X-Actor-Role": "employee"},
        )
        assert employee_resolve.status_code == 403
        resolved = client.post(
            f"/api/appeals/{appeal_id}/resolve",
            json={"status": "approved", "resolution": "业务必要，例外通过"},
            headers=headers,
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "approved"
        assert client.get(f"/api/documents/{doc_id}").json()["review_status"] == "resolved"

        events = client.get("/api/audit/events", params={"q": "申诉"}).json()
        assert events["total"] >= 2
        csv_resp = client.get("/api/exports/audit", params={"q": "申诉"})
        assert csv_resp.status_code == 200
        assert "event_id" in csv_resp.text


def test_trace_precheck_exports_trends_and_llm_usage(tmp_path):
    with TestClient(_app(tmp_path)) as client:
        created = client.post(
            "/api/documents",
            files={"file": ("meal.txt", "餐饮小票\n商户名称: 城南咖啡\n消费日期: 2026-12-10\n合计: ￥360.00\n".encode(), "text/plain")},
        ).json()
        doc_id = created["id"]
        client.patch(f"/api/documents/{doc_id}", json={"fields": {"seller_name": "城南咖啡", "issue_date": "2026-12-10", "total_amount": 360.0, "category": "餐饮", "document_type": "小票"}})
        trace = client.get(f"/api/documents/{doc_id}/trace", params={"field": "seller_name"}).json()
        assert trace["found"] is True
        assert "城南咖啡" in trace["snippet"]
        trace_amount = client.get(f"/api/documents/{doc_id}/trace", params={"field": "total_amount"}).json()
        assert trace_amount["found"] is True

        fields = _fields(category="餐饮", total_amount=360.0)
        precheck = client.post("/api/precheck", json={"fields": fields, "evaluation_date": "2026-12-20"}).json()
        assert precheck["status"] == "review"
        assert any("餐饮" in item for item in precheck["suggestions"])

        for fmt, content_type in (("csv", "text/csv"), ("xlsx", "spreadsheetml")):
            export = client.get("/api/exports/documents", params={"format": fmt})
            assert export.status_code == 200
            assert content_type in export.headers["content-type"]
            assert len(export.content) > 20

        search = client.get("/api/audit/events", params={"q": "OCR"})
        assert search.status_code == 200
        trends = client.get("/api/dashboard/trends", params={"days": 7}).json()
        assert len(trends["items"]) == 7
        usage = client.get("/api/llm/usage").json()
        assert usage["usage"]["calls"] == 0
        assert usage["config"]["model"]
        finance = client.get("/api/finance/config").json()
        assert finance["exchange_rates"]["rates"]["USD"] == 7.1


def test_multicurrency_budget_supplier_team_and_invoice_verification(tmp_path):
    rates = load_exchange_rates()
    assert convert_amount(100, "USD", exchange_rates=rates)["base_amount"] == 710.0
    context = {"employee_id": "E101"}
    usd = _fields(total_amount=500.0, subtotal_amount=458.72, tax_amount=41.28, currency="USD")
    usd_result = evaluate_risk(usd, [], evaluation_date="2026-12-20")
    assert not any(check["key"] == "fx_conversion" and check["status"] == "triggered" for check in usd_result["checks"])
    assert usd_result["flags"]["base_amount"] == 3550.0

    missing_currency = evaluate_risk(_fields(currency="AUD"), [], evaluation_date="2026-12-20")
    # AUD is not in allowed_currencies and has no configured rate.
    assert missing_currency["flags"]["unsupported_currency"] is True

    blacklisted = evaluate_risk(_fields(seller_name="异常商户示例有限公司"), [], evaluation_date="2026-12-20")
    assert blacklisted["flags"]["supplier_blacklisted"] is True
    assert any(check["key"] == "supplier_risk" and check["blocking"] for check in blacklisted["blocking_findings"])

    existing = [
        {
            "id": "old-1",
            "status": "submitted",
            "created_at": "2026-12-01T10:00:00",
            "employee_id": "E101",
            "fields": _fields(invoice_number="OLD-1", issue_date="2026-12-10", total_amount=3000.0),
        }
    ]
    budget = evaluate_risk(_fields(invoice_number="NEW-1", issue_date="2026-12-12", total_amount=5200.0), existing, evaluation_date="2026-12-20", context=context)
    assert budget["flags"]["budget_exceeded"] is True

    team_docs = [
        {"id": "t1", "status": "submitted", "employee_id": "E1", "fields": _fields(invoice_number="T1", seller_name="同一商户", issue_date="2026-12-10")},
        {"id": "t2", "status": "submitted", "employee_id": "E2", "fields": _fields(invoice_number="T2", seller_name="同一商户", issue_date="2026-12-10")},
    ]
    team = evaluate_risk(_fields(invoice_number="T3", seller_name="同一商户", issue_date="2026-12-11"), team_docs, evaluation_date="2026-12-20", employee_id="E3", context={"employee_id": "E3"})
    assert team["flags"]["team_anomaly"] is True

    with TestClient(_app(tmp_path / "app")) as client:
        created = client.post(
            "/api/documents",
            files={"file": ("void.txt", "增值税电子普通发票\n销售方名称：上海智造科技有限公司\n发票号码：VOID20261224\n开票日期：2026年12月10日\n价税合计：￥109.00\n".encode("utf-8"), "text/plain")},
        ).json()
        doc_id = created["id"]
        client.patch(f"/api/documents/{doc_id}", json={"fields": {"document_type": "发票", "seller_name": "上海智造科技有限公司", "invoice_number": "VOID20261224", "issue_date": "2026-12-10", "buyer_name": "杭州澄川智能科技有限公司", "total_amount": 109.0, "category": "办公/云服务"}})
        verify = client.post(f"/api/documents/{doc_id}/verify-invoice", json={"provider": "mock"})
        assert verify.status_code == 200
        body = verify.json()
        assert body["verification"]["status"] == "void"
        assert body["verification"]["valid"] is False
        assert body["document"]["policy_status"] == "blocked"
        assert any(check["key"] == "invoice_verification" for check in body["document"]["risk_result"]["blocking_findings"])

        # USD 500 -> 3550 CNY exceeds single_amount_limit after FX conversion.
        usd_precheck = client.post(
            "/api/precheck",
            json={"fields": _fields(total_amount=500.0, subtotal_amount=458.72, tax_amount=41.28, currency="USD"), "evaluation_date": "2026-12-20"},
        ).json()
        assert usd_precheck["fx_conversion"]["base_amount"] == 3550.0
        assert usd_precheck["policy_result"]["status"] == "blocked"
        assert any(rule["rule_key"] == "single_amount_limit" for rule in usd_precheck["policy_result"]["matched_rules"])
