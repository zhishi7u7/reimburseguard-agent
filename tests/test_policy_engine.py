import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.policy_engine import (
    PolicyStore,
    PolicyValidationError,
    evaluate_policy_rules,
    load_default_policy,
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


def test_default_policy_yaml_contains_required_rule_types_and_clauses():
    policy = load_default_policy()
    types = {rule["type"] for rule in policy["rules"]}
    assert {
        "amount_limit",
        "category_threshold",
        "require_approval_over",
        "submission_window_days",
        "duplicate_policy",
        "allowed_categories",
    } <= types
    single = next(rule for rule in policy["rules"] if rule["rule_key"] == "single_amount_limit")
    assert single["condition"]["limit"] == 2000.0
    assert single["effect"] == "block"
    assert single["clause_ref"].startswith("第 3.2 条")
    lodging = next(rule for rule in policy["rules"] if rule["rule_key"] == "lodging_first_tier_p5_p6")
    assert lodging["condition"] == {"limit": 600.0, "per": "night"}
    assert set(lodging["scope"]["grade"]) == {"P5", "P6"}


def test_amount_limit_scope_grade_and_city_tier_and_per_night():
    policy = load_default_policy()
    fields = _fields(category="差旅住宿", total_amount=688.0)
    ctx = {"grade": "P6", "city_tier": 1, "nights": 1, "evaluation_date": "2026-07-10"}
    result = evaluate_policy_rules(policy, fields, ctx)
    assert result["status"] == "blocked"
    keys = [rule["rule_key"] for rule in result["matched_rules"]]
    assert "lodging_first_tier_p5_p6" in keys
    lodging = next(rule for rule in result["matched_rules"] if rule["rule_key"] == "lodging_first_tier_p5_p6")
    assert lodging["clause_ref"] == "第 4.1 条 一线城市住宿标准 600 元/晚"
    assert lodging["effect"] == "block"
    assert lodging["rule_id"]

    p7 = evaluate_policy_rules(policy, fields, {**ctx, "grade": "P7"})
    assert "lodging_first_tier_p5_p6" not in [rule["rule_key"] for rule in p7["matched_rules"]]
    tier2 = evaluate_policy_rules(policy, fields, {**ctx, "city_tier": 2})
    assert "lodging_first_tier_p5_p6" not in [rule["rule_key"] for rule in tier2["matched_rules"]]

    two_nights = evaluate_policy_rules(policy, {**fields, "total_amount": 1100.0}, {**ctx, "nights": 2})
    assert "lodging_first_tier_p5_p6" not in [rule["rule_key"] for rule in two_nights["matched_rules"]]


def test_category_warning_approval_and_submission_window():
    policy = load_default_policy()
    meal = evaluate_policy_rules(policy, _fields(category="餐饮", total_amount=360.0), {"evaluation_date": "2026-07-10"})
    assert meal["status"] == "warning"
    assert any("建议阈值 300.00" in item for item in meal["warnings"])

    big = evaluate_policy_rules(policy, _fields(total_amount=5200.0), {"evaluation_date": "2026-07-10"})
    assert big["status"] == "blocked"
    assert big["requires_approval"] is True
    assert big["required_approvals"]
    assert any(rule["rule_key"] == "total_approval_over_5000" for rule in big["matched_rules"])

    late = evaluate_policy_rules(policy, _fields(issue_date="2026-05-01"), {"evaluation_date": "2026-07-10"})
    assert late["status"] == "warning"
    assert any("超过 60 天提交" in item for item in late["warnings"])
    overdue_rule = next(rule for rule in late["matched_rules"] if rule["rule_key"] == "submission_window_60_days")
    assert overdue_rule["clause_ref"].startswith("第 6.1 条")


def test_duplicate_and_allowed_category_rules():
    policy = load_default_policy()
    duplicate = evaluate_policy_rules(policy, _fields(), {"evaluation_date": "2026-07-10", "duplicate_of": "doc-old"})
    assert duplicate["status"] == "blocked"
    assert "疑似重复报销" in duplicate["blockers"]
    assert any(rule["rule_key"] == "duplicate_expense" for rule in duplicate["matched_rules"])

    bad_category = evaluate_policy_rules(policy, _fields(category="娱乐消费"), {"evaluation_date": "2026-07-10"})
    assert bad_category["status"] == "blocked"
    assert any("不在允许报销范围" in item for item in bad_category["blockers"])


def test_most_specific_rule_wins_when_same_condition_overlaps():
    policy = {
        "id": "p",
        "name": "overlap",
        "version": "1",
        "status": "active",
        "effective_from": "2026-01-01",
        "effective_to": None,
        "rules": [
            {
                "id": "r-general", "rule_key": "general", "type": "amount_limit",
                "scope": {}, "condition": {"limit": 5000, "per": "transaction"},
                "effect": "block", "message_template": "通用金额超限", "clause_ref": "通用条款",
                "priority": 100, "enabled": True,
            },
            {
                "id": "r-specific", "rule_key": "specific", "type": "amount_limit",
                "scope": {"category": "差旅住宿", "city_tier": 1},
                "condition": {"limit": 600, "per": "transaction"},
                "effect": "warn", "message_template": "一线住宿超限", "clause_ref": "专属条款",
                "priority": 10, "enabled": True,
            },
        ],
    }
    result = evaluate_policy_rules(
        policy,
        _fields(category="差旅住宿", total_amount=1000.0),
        {"city_tier": 1, "evaluation_date": "2026-07-10"},
    )
    assert len(result["matched_rules"]) == 1
    assert result["matched_rules"][0]["rule_key"] == "specific"
    assert result["matched_rules"][0]["specificity"] > 0
    assert result["status"] == "warning"


def test_policy_store_crud_versions_and_simulation_reflects_rule_edits(tmp_path):
    store = PolicyStore(tmp_path / "app.db")
    seeded = store.get_active_policy()
    assert seeded and seeded["status"] == "active"
    draft = store.create_policy(
        {
            "name": "差旅专项政策",
            "version": "2.0.0",
            "effective_from": "2026-01-01",
            "effective_to": "2027-12-31",
            "rules": [
                {
                    "rule_key": "meal_block",
                    "type": "category_threshold",
                    "scope": {"category": "餐饮"},
                    "condition": {"threshold": 80},
                    "effect": "block",
                    "message_template": "餐饮超过 {threshold:.2f} 元需专项审批",
                    "clause_ref": "测试条款 1.1",
                    "priority": 90,
                    "enabled": True,
                }
            ],
        }
    )
    assert draft["status"] == "draft"
    try:
        store.add_rule(draft["id"], {"rule_key": "bad", "type": "not-a-type", "clause_ref": "x"})
        assert False, "invalid rule type must raise"
    except PolicyValidationError:
        pass
    fields = _fields(category="餐饮", total_amount=100.0)
    before = evaluate_policy_rules(draft, fields, {"evaluation_date": "2026-07-10"})
    assert before["status"] == "blocked"

    rule = draft["rules"][0]
    updated = store.update_rule(draft["id"], rule["id"], {"condition": {"threshold": 150}})
    assert updated["condition"]["threshold"] == 150.0
    after = evaluate_policy_rules(store.get_policy(draft["id"]), fields, {"evaluation_date": "2026-07-10"})
    assert after["status"] == "pass"

    added = store.add_rule(
        draft["id"],
        {
            "rule_key": "transport_warn",
            "type": "category_threshold",
            "scope": {"category": "交通出行"},
            "condition": {"threshold": 50},
            "effect": "warn",
            "message_template": "交通超阈值",
            "clause_ref": "测试条款 2.1",
        },
    )
    store.activate_policy(draft["id"])
    assert store.get_active_policy()["id"] == draft["id"]
    assert store.get_policy(seeded["id"])["status"] == "archived"
    assert store.get_rule(added["id"])["rule_key"] == "transport_warn"

    store.update_rule(draft["id"], added["id"], {"enabled": False})
    store.delete_rule(draft["id"], added["id"])
    store.activate_policy(seeded["id"])
    assert store.get_active_policy()["id"] == seeded["id"]



def test_policy_api_simulate_requires_no_persistence_and_changes_after_rule_edit(tmp_path):
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    client = TestClient(app)
    policies = client.get("/api/policies").json()
    assert len(policies) == 1
    active = policies[0]

    payload = {
        "fields": _fields(category="餐饮", total_amount=100.0),
        "context": {"evaluation_date": "2026-07-10"},
    }
    first = client.post("/api/policies/simulate", json=payload)
    assert first.status_code == 200
    assert first.json()["status"] == "pass"

    rule = client.post(
        f"/api/policies/{active['id']}/rules",
        json={
            "rule_key": "meal_test_rule",
            "type": "category_threshold",
            "scope": {"category": "餐饮"},
            "condition": {"threshold": 80},
            "effect": "block",
            "message_template": "餐饮超过测试阈值",
            "clause_ref": "第 9.9 条 测试条款",
            "priority": 99,
            "enabled": True,
        },
    )
    assert rule.status_code == 201
    second = client.post("/api/policies/simulate", json=payload)
    assert second.status_code == 200
    assert second.json()["status"] == "blocked"
    assert second.json()["matched_rules"][0]["clause_ref"] == "第 9.9 条 测试条款"
    assert not any(e["document_id"] for e in app.state.policy_store.list_evaluations("x"))


def test_policy_check_audit_contains_policy_id_version_and_clause(tmp_path):
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    client = TestClient(app)
    created = client.post(
        "/api/documents",
        files={"file": ("meal.txt", "餐饮小票\n商户名称: 城南咖啡\n消费日期: 2026-07-01\n合计: ￥360.00\n".encode(), "text/plain")},
    ).json()
    checked = client.post(f"/api/documents/{created['id']}/policy-check")
    assert checked.status_code == 200
    result = checked.json()
    assert result["policy_id"]
    assert result["policy_version"] == "1.0.0"
    assert any(item["clause_ref"].startswith("第 5.3 条") for item in result["matched_rules"])

    audit = client.get(f"/api/documents/{created['id']}/audit").json()
    event = next(item for item in audit if item["event_type"] == "policy_checked")
    assert event["detail"]["policy_id"] == "policy-default-v1"
    assert event["detail"]["policy_version"] == "1.0.0"
    assert event["detail"]["version"] == "1.0.0"
    assert any(str(clause).startswith("第 5.3 条") for clause in event["detail"]["clauses"])
    assert event["detail"]["clause_refs"]

    evaluations = client.get(f"/api/documents/{created['id']}/policy-evaluations").json()
    assert evaluations[-1]["policy_id"] == "policy-default-v1"
    assert evaluations[-1]["clauses"][0]["clause_ref"]
