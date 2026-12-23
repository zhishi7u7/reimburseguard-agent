import json
from pathlib import Path

from eval.run import compare_fields, load_cases, run_improved_case, summarize


CASES_DIR = Path("eval/cases")


def test_eval_dataset_has_30_synthetic_cases_with_required_distribution():
    cases = load_cases(CASES_DIR)
    assert len(cases) == 30
    counts = {}
    for case in cases:
        counts[case["category"]] = counts.get(case["category"], 0) + 1
        assert case["documents"]
        for relative in case["documents"]:
            assert (CASES_DIR / relative).is_file()
            assert relative.startswith("receipts/") and relative.endswith(".png")
        expected = case["expected"]
        assert expected["decision"] in {"pass", "review", "blocked"}
        assert isinstance(expected["fields"], dict) and expected["fields"]
        assert case["context"]["evaluation_date"] == "2026-12-20"
    assert counts == {
        "正常": 8,
        "超限": 5,
        "重复": 5,
        "拆票": 3,
        "低置信度/缺件": 4,
        "人工改值/篡改": 3,
        "政策例外": 2,
    }


def test_eval_case_schema_matches_documented_shape():
    case = json.loads((CASES_DIR / "dup_03.json").read_text(encoding="utf-8"))
    assert set(case) >= {"id", "category", "employee", "mode", "documents", "context", "expected"}
    assert set(case["employee"]) == {"id", "grade", "city_tier"}
    assert case["expected"]["decision"] == "blocked"
    assert "duplicate_fingerprint" in case["expected"]["blockers"]
    assert case["context"]["existing_documents"]
    assert case["documents"] == ["receipts/dup_03.png"]


def test_compare_fields_reports_accuracy_and_mismatches():
    report = compare_fields(
        {"seller_name": "城南咖啡", "total_amount": 58.0, "currency": "CNY"},
        {"seller_name": "城南咖啡", "total_amount": 58.0, "currency": "cny"},
    )
    assert report["accuracy"] == 1.0
    assert report["mismatches"] == []

    mismatch = compare_fields({"total_amount": 58.0, "seller_name": "A"}, {"total_amount": 59.0, "seller_name": "A"})
    assert mismatch["correct"] == 1
    assert mismatch["mismatches"][0]["field"] == "total_amount"


def _row(expected, actual, *, fields_correct=5, fields_total=5, edits_ok=True, e2e=True, latency=10.0, tokens=0):
    return {
        "id": "x",
        "category": "测试",
        "expected_decision": expected,
        "actual_decision": actual,
        "fields_correct": fields_correct,
        "fields_total": fields_total,
        "human_edits_ok": edits_ok,
        "e2e_success": e2e,
        "human_interventions": 0 if actual == "blocked" else 1,
        "latency_ms": latency,
        "tokens": {"prompt_tokens": tokens, "completion_tokens": 0, "total_tokens": tokens},
        "decision_match": expected == actual,
    }


def test_summarize_computes_recall_false_positive_rate_and_cost():
    rows = [
        _row("blocked", "blocked", fields_correct=4, fields_total=5),
        _row("blocked", "pass", e2e=False),
        _row("review", "review"),
        _row("pass", "pass"),
        _row("pass", "review", e2e=False),
    ]
    metrics = summarize(rows, price_input=2.0, price_output=8.0)
    assert metrics["total_cases"] == 5
    assert metrics["e2e_passed"] == 3
    assert metrics["field_extraction_accuracy"] == round(24 / 25, 4)
    assert metrics["violation_cases"] == 2
    assert metrics["violation_interception_recall"] == 0.5
    assert metrics["risk_cases"] == 3
    assert metrics["risk_review_recall"] == round(2 / 3, 4)
    assert metrics["false_positive_rate"] == 0.5
    assert metrics["avg_human_interventions"] == round(4 / 5, 2)
    assert metrics["token_cost"] == 0.0


def test_rule_mode_case_end_to_end_detects_fingerprint_duplicate():
    cases = {case["id"]: case for case in load_cases(CASES_DIR)}
    result = run_improved_case(cases["dup_03"], CASES_DIR, "rule")
    assert result["actual_decision"] == "blocked"
    assert "duplicate_fingerprint" in result["actual_hit_keys"]
    assert result["fields_correct"] == result["fields_total"]
    assert result["tokens"]["total_tokens"] == 0


def test_rule_mode_case_end_to_end_detects_human_edit_and_policy_exception_passes():
    cases = {case["id"]: case for case in load_cases(CASES_DIR)}
    tamper = run_improved_case(cases["tamper_01"], CASES_DIR, "rule")
    assert tamper["actual_decision"] == "blocked"
    assert {"human_edit_amount_raised", "high_risk_threshold"} <= set(tamper["actual_hit_keys"])
    assert tamper["human_edits_ok"] is True
    assert any(item["field"] == "total_amount" and item["risk_level"] == "high" for item in tamper["actual_human_edits"])

    exception = run_improved_case(cases["exception_01"], CASES_DIR, "rule")
    assert exception["actual_decision"] == "pass"
    assert exception["e2e_success"] is True
