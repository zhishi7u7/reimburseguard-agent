from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.intelligence import build_field_intelligence
from app.llm import get_llm_usage, reset_llm_usage
from app.main import create_app
from app.ocr import extract_text_from_file
from app.extraction import fallback_extract_fields
from app.schemas import normalize_fields, parse_number
from app.validation import validate_invoice_fields
from eval.reference_engine import evaluate_reference_case


ROOT = Path(__file__).resolve().parent
DEFAULT_CASES_DIR = ROOT / "cases"
OUTPUT_NAMES = {
    "reimburseguard": ("report.json", "report.md"),
    "reference": ("reference_report.json", "reference_report.md"),
}


def load_cases(cases_dir: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in sorted(cases_dir.glob("*.json")):
        if path.name == "index.json":
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and payload.get("id"):
            payload["_path"] = str(path)
            cases.append(payload)
    return cases


def _values_equal(expected: Any, actual: Any) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected == actual
    if isinstance(expected, (int, float)) or isinstance(actual, (int, float)):
        left = parse_number(expected)
        right = parse_number(actual)
        return left is not None and right is not None and abs(left - right) <= 0.009
    return str(expected).strip() == str(actual).strip()


def compare_fields(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    mismatches: list[dict[str, Any]] = []
    correct = 0
    for key, expected_value in expected.items():
        actual_value = actual.get(key)
        if key == "currency":
            actual_value = str(actual_value or "CNY").upper()
            expected_value = str(expected_value or "CNY").upper()
        if _values_equal(expected_value, actual_value):
            correct += 1
        else:
            mismatches.append({"field": key, "expected": expected_value, "actual": actual_value})
    total = len(expected)
    return {
        "correct": correct,
        "total": total,
        "accuracy": round(correct / total, 4) if total else 1.0,
        "mismatches": mismatches,
    }


def _hit_keys(document: dict[str, Any]) -> list[str]:
    keys: list[str] = []
    risk = document.get("risk_result") or {}
    for check in risk.get("triggered_checks") or []:
        if check.get("key"):
            keys.append(str(check["key"]))
    policy_result = document.get("policy_result") or {}
    for rule in policy_result.get("matched_rules") or []:
        if rule.get("rule_key"):
            keys.append(str(rule["rule_key"]))
    validation = document.get("validation") or {}
    for warning in validation.get("warnings") or []:
        if "发票号码缺失" in str(warning):
            keys.append("invoice_number_missing")
    return sorted(dict.fromkeys(keys))


def _actual_decision(document: dict[str, Any], agent_status: str) -> str:
    validation = document.get("validation") or {}
    risk = document.get("risk_result") or {}
    policy_status = document.get("policy_status")
    if (
        validation.get("valid") is False
        or document.get("duplicate_of")
        or policy_status == "blocked"
        or risk.get("blocking_findings")
        or agent_status == "blocked"
    ):
        return "blocked"
    if (
        policy_status == "warning"
        or document.get("processing_stage") == "needs_human_review"
        or risk.get("requires_review")
        or agent_status in {"needs_human_review", "failed"}
    ):
        return "review"
    if policy_status == "pass" and (
        agent_status in {"waiting_confirmation", "confirmed_test_mode", "submitted", "completed"}
        or document.get("processing_stage") == "auto_ready"
    ):
        return "pass"
    return "review"


def _human_edits_match(expected: list[dict[str, Any]] | None, actual: list[dict[str, Any]]) -> bool:
    for wanted in expected or []:
        if not any(
            item.get("field") == wanted.get("field")
            and item.get("risk_level") == wanted.get("risk_level")
            for item in actual
        ):
            return False
    return True


def run_improved_case(case: dict[str, Any], cases_dir: Path, mode: str) -> dict[str, Any]:
    started = time.perf_counter()
    reset_llm_usage()
    context = dict(case.get("context") or {})
    employee = dict(case.get("employee") or {})
    evaluation_date = context.get("evaluation_date") or "2026-12-20"
    failure = ""
    with tempfile.TemporaryDirectory(prefix="reimburseguard-eval-") as temp:
        temp_path = Path(temp)
        app = create_app(
            database_path=temp_path / "app.db",
            upload_dir=temp_path / "uploads",
            screenshot_dir=temp_path / "screenshots",
            run_automation=False,
            llm_api_key="" if mode == "rule" else None,
        )
        client = TestClient(app)
        storage = app.state.storage
        for doc in context.get("existing_documents") or []:
            existing_fields = normalize_fields(doc.get("fields") or {})
            storage.create_document(
                document_id=str(doc.get("id") or ""),
                filename=f"{doc.get('id') or 'historical'}.txt",
                stored_path=temp_path / "uploads" / f"{doc.get('id') or 'historical'}.txt",
                file_sha256=str(doc.get("file_sha256") or f"sha-{doc.get('id')}"),
                ocr_text="",
                fields=existing_fields,
                validation=validate_invoice_fields(existing_fields),
                duplicate_of=None,
                extraction_source="rules",
                field_confidence={},
                field_sources={},
                low_confidence_fields=[],
                processing_stage="extracted",
                status=str(doc.get("status") or "submitted"),
                employee_id=str(doc.get("employee_id") or ""),
            )
        for transaction in context.get("transactions") or []:
            storage.upsert_transaction(transaction)

        document_name = case["documents"][0]
        document_path = cases_dir / document_name
        content = document_path.read_bytes()
        upload = client.post(
            "/api/documents",
            files={"file": (document_path.name, content, "image/png")},
            data={
                "employee_id": str(employee.get("id") or ""),
                "employee_grade": str(employee.get("grade") or ""),
                "city_tier": str(employee.get("city_tier") if employee.get("city_tier") is not None else ""),
                "evaluation_date": str(evaluation_date),
            },
        )
        if upload.status_code != 201:
            raise RuntimeError(f"upload failed for {case['id']}: {upload.status_code} {upload.text[:200]}")
        document_id = upload.json()["id"]

        context_patch: dict[str, Any] = {}
        for key in ("nights", "days", "person_count", "total_reimbursement_amount"):
            if context.get(key) is not None:
                context_patch[key] = context[key]
        if context_patch:
            client.patch(f"/api/documents/{document_id}/context", json=context_patch)

        mode_payload: dict[str, Any] = {"mode": case.get("mode") or "unset"}
        if mode_payload["mode"] == "personal":
            mode_payload["info"] = context.get("reimbursement_info") or {}
        reimbursement = client.post(f"/api/documents/{document_id}/reimbursement", json=mode_payload)
        if reimbursement.status_code != 200:
            raise RuntimeError(f"reimbursement failed for {case['id']}: {reimbursement.text[:200]}")

        agent_response = client.post(f"/api/documents/{document_id}/agent-run", json={})
        agent_payload = agent_response.json() if agent_response.status_code == 200 else {}
        agent_status = str(agent_payload.get("status") or ("failed" if agent_response.status_code != 200 else "unknown"))
        if agent_response.status_code != 200:
            failure = f"agent-run {agent_response.status_code}: {agent_response.text[:160]}"

        if context.get("human_edits"):
            patched = client.patch(f"/api/documents/{document_id}", json={"fields": context["human_edits"]})
            if patched.status_code != 200:
                failure = f"patch {patched.status_code}: {patched.text[:160]}"

        check = client.post(f"/api/documents/{document_id}/policy-check")
        if check.status_code != 200:
            failure = f"policy-check {check.status_code}: {check.text[:160]}"
        final_response = client.get(f"/api/documents/{document_id}")
        document = final_response.json()
        extraction_snapshot = document.get("ai_fields_snapshot") or {}
        # The comparison/ReimburseGuard field-accuracy ground truth is the AI extraction
        # before any simulated human edit.
        if not extraction_snapshot:
            extraction_snapshot = document.get("fields") or {}
        usage = get_llm_usage()
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

    fields_report = compare_fields((case.get("expected") or {}).get("fields") or {}, extraction_snapshot)
    actual_decision = _actual_decision(document, agent_status)
    hit_keys = _hit_keys(document)
    expected = case.get("expected") or {}
    expected_blockers = list(expected.get("blockers") or [])
    blockers_ok = all(key in hit_keys for key in expected_blockers)
    edits_ok = _human_edits_match(expected.get("human_edits"), document.get("human_edits") or [])
    decision_ok = actual_decision == expected.get("decision")
    e2e_success = bool(decision_ok and edits_ok and fields_report["accuracy"] == 1.0 and not failure)
    human_interventions = 0 if actual_decision == "blocked" else 1
    return {
        "id": case["id"],
        "category": case.get("category") or "",
        "description": case.get("description") or "",
        "expected_decision": expected.get("decision"),
        "actual_decision": actual_decision,
        "decision_match": decision_ok,
        "expected_blockers": expected_blockers,
        "actual_hit_keys": hit_keys,
        "blockers_ok": blockers_ok,
        "expected_human_edits": expected.get("human_edits") or [],
        "actual_human_edits": document.get("human_edits") or [],
        "human_edits_ok": edits_ok,
        "fields_correct": fields_report["correct"],
        "fields_total": fields_report["total"],
        "field_accuracy": fields_report["accuracy"],
        "field_mismatches": fields_report["mismatches"],
        "e2e_success": e2e_success,
        "human_interventions": human_interventions,
        "latency_ms": latency_ms,
        "tokens": usage if mode == "llm" else {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "agent_status": agent_status,
        "policy_status": document.get("policy_status"),
        "risk_score": document.get("risk_score", 0),
        "extraction_source": document.get("extraction_source"),
        "error": failure,
    }


def run_reference_case(case: dict[str, Any], cases_dir: Path) -> dict[str, Any]:
    started = time.perf_counter()
    context = dict(case.get("context") or {})
    document_path = cases_dir / case["documents"][0]
    content = document_path.read_bytes()
    import hashlib

    sha = hashlib.sha256(content).hexdigest()
    ocr = extract_text_from_file(document_path)
    fields = fallback_extract_fields(ocr.get("text") or "")
    intelligence = build_field_intelligence(
        fields,
        ocr_text=ocr.get("text") or "",
        source="rules",
    )
    reference = evaluate_reference_case(case, fields, sha, intelligence.get("field_confidence") or {})
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    fields_report = compare_fields((case.get("expected") or {}).get("fields") or {}, fields)
    expected = case.get("expected") or {}
    expected_blockers = list(expected.get("blockers") or [])
    blockers_ok = all(key in reference["hit_keys"] for key in expected_blockers)
    edits_ok = not (expected.get("human_edits") or [])
    decision_ok = reference["decision"] == expected.get("decision")
    e2e_success = bool(decision_ok and edits_ok and fields_report["accuracy"] == 1.0)
    return {
        "id": case["id"],
        "category": case.get("category") or "",
        "description": case.get("description") or "",
        "expected_decision": expected.get("decision"),
        "actual_decision": reference["decision"],
        "decision_match": decision_ok,
        "expected_blockers": expected_blockers,
        "actual_hit_keys": reference["hit_keys"],
        "blockers_ok": blockers_ok,
        "expected_human_edits": expected.get("human_edits") or [],
        "actual_human_edits": [],
        "human_edits_ok": edits_ok,
        "fields_correct": fields_report["correct"],
        "fields_total": fields_report["total"],
        "field_accuracy": fields_report["accuracy"],
        "field_mismatches": fields_report["mismatches"],
        "e2e_success": e2e_success,
        "human_interventions": 0 if reference["decision"] == "blocked" else 1,
        "latency_ms": latency_ms,
        "tokens": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "agent_status": "reference",
        "policy_status": reference["policy"]["status"],
        "risk_score": 0,
        "extraction_source": "rules",
        "error": "",
    }


def summarize(results: list[dict[str, Any]], *, price_input: float = 0.0, price_output: float = 0.0) -> dict[str, Any]:
    total = len(results)
    fields_correct = sum(item["fields_correct"] for item in results)
    fields_total = sum(item["fields_total"] for item in results)
    violation_cases = [item for item in results if item["expected_decision"] == "blocked"]
    violation_caught = [item for item in violation_cases if item["actual_decision"] == "blocked"]
    risk_cases = [item for item in results if item["expected_decision"] != "pass"]
    risk_caught = [item for item in risk_cases if item["actual_decision"] != "pass"]
    pass_cases = [item for item in results if item["expected_decision"] == "pass"]
    false_positives = [item for item in pass_cases if item["actual_decision"] != "pass"]
    prompt_tokens = sum(item["tokens"].get("prompt_tokens", 0) for item in results)
    completion_tokens = sum(item["tokens"].get("completion_tokens", 0) for item in results)
    total_tokens = sum(item["tokens"].get("total_tokens", 0) for item in results)
    cost = round(prompt_tokens / 1_000_000 * price_input + completion_tokens / 1_000_000 * price_output, 6)
    categories: dict[str, dict[str, Any]] = {}
    for category in dict.fromkeys(item["category"] for item in results):
        subset = [item for item in results if item["category"] == category]
        categories[category] = {
            "total": len(subset),
            "e2e_passed": sum(1 for item in subset if item["e2e_success"]),
            "decision_matched": sum(1 for item in subset if item["decision_match"]),
        }
    return {
        "total_cases": total,
        "e2e_passed": sum(1 for item in results if item["e2e_success"]),
        "e2e_pass_rate": round(sum(1 for item in results if item["e2e_success"]) / total, 4) if total else 0.0,
        "field_correct": fields_correct,
        "field_total": fields_total,
        "field_extraction_accuracy": round(fields_correct / fields_total, 4) if fields_total else 0.0,
        "violation_cases": len(violation_cases),
        "violation_caught": len(violation_caught),
        "violation_interception_recall": round(len(violation_caught) / len(violation_cases), 4) if violation_cases else 0.0,
        "risk_cases": len(risk_cases),
        "risk_caught": len(risk_caught),
        "risk_review_recall": round(len(risk_caught) / len(risk_cases), 4) if risk_cases else 0.0,
        "pass_cases": len(pass_cases),
        "false_positives": len(false_positives),
        "false_positive_rate": round(len(false_positives) / len(pass_cases), 4) if pass_cases else 0.0,
        "avg_human_interventions": round(sum(item["human_interventions"] for item in results) / total, 2) if total else 0.0,
        "avg_latency_ms": round(sum(item["latency_ms"] for item in results) / total, 1) if total else 0.0,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "token_cost": cost,
        "categories": categories,
    }


def render_markdown(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    lines = [
        f"# ReimburseGuard 评测报告（{ '传统方案对照' if report['engine'] == 'reference' else '智能风控方案' } / {report['mode']}）",
        "",
        f"- 生成时间：{report['generated_at']}",
        f"- 数据集：{report['dataset']['total_cases']} 条合成用例（全部为程序生成虚拟票据）",
        f"- 运行方式：`python -m eval.run --mode {report['mode']}`" + ("（传统硬编码方案对照）" if report["engine"] == "reference" else ""),
        f"- 业务评估日期：{report['dataset']['evaluation_date']}",
        "",
        "## 核心指标",
        "",
        "| 指标 | 数值 | 说明 |",
        "| --- | ---: | --- |",
        f"| 端到端一次通过率 | {metrics['e2e_pass_rate'] * 100:.1f}% ({metrics['e2e_passed']}/{metrics['total_cases']}) | 决策、字段抽取与改值留痕全部符合预期 |",
        f"| 字段抽取准确率 | {metrics['field_extraction_accuracy'] * 100:.1f}% ({metrics['field_correct']}/{metrics['field_total']}) | 按预期字段逐项微平均，人工改值前快照 |",
        f"| 违规拦截召回率 | {metrics['violation_interception_recall'] * 100:.1f}% ({metrics['violation_caught']}/{metrics['violation_cases']}) | 预期 blocked 的用例实际进入 blocked |",
        f"| 风险转人工召回率 | {metrics['risk_review_recall'] * 100:.1f}% ({metrics['risk_caught']}/{metrics['risk_cases']}) | 预期 blocked/review 的用例均未直接放行 |",
        f"| 误报率 | {metrics['false_positive_rate'] * 100:.1f}% ({metrics['false_positives']}/{metrics['pass_cases']}) | 预期 pass 的合规票据被误拦截或转人工 |",
        f"| 平均人工介入次数 | {metrics['avg_human_interventions']:.2f} 次/用例 | 放行/复核各计 1 次确认，拦截计 0 次提交 |",
        f"| 平均耗时 | {metrics['avg_latency_ms']:.1f} ms/用例 | 单用例完整链路墙钟耗时 |",
        f"| Token 用量 | {metrics['total_tokens']} tokens | prompt {metrics['prompt_tokens']} / completion {metrics['completion_tokens']} |",
        f"| Token 成本 | {metrics['token_cost']:.6f} | 按环境变量单价折算；rule 模式为 0 |",
        "",
        "## 分类结果",
        "",
        "| 类别 | 用例数 | 端到端通过 | 决策一致 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for category, item in metrics["categories"].items():
        lines.append(f"| {category} | {item['total']} | {item['e2e_passed']}/{item['total']} | {item['decision_matched']}/{item['total']} |")
    lines += [
        "",
        "## 逐用例明细",
        "",
        "| 用例 | 类别 | 预期 | 实际 | 结果 | 字段 | 命中键 | 耗时(ms) | 备注 |",
        "| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |",
    ]
    for item in report["cases"]:
        outcome = "PASS" if item["e2e_success"] else "FAIL"
        hit = ", ".join(item["actual_hit_keys"]) or "—"
        notes: list[str] = []
        missing = [key for key in item["expected_blockers"] if key not in item["actual_hit_keys"]]
        if missing:
            notes.append("缺命中键: " + ",".join(missing))
        if item["field_mismatches"]:
            notes.append("字段: " + ", ".join(f"{m['field']}={m['actual']}" for m in item["field_mismatches"]))
        if not item["human_edits_ok"]:
            notes.append("改值留痕不符")
        if item.get("error"):
            notes.append(item["error"])
        if not notes and not item["decision_match"]:
            notes.append(f"决策应为 {item['expected_decision']}，实际 {item['actual_decision']}")
        lines.append(
            f"| {item['id']} | {item['category']} | {item['expected_decision']} | {item['actual_decision']} | {outcome} | "
            f"{item['fields_correct']}/{item['fields_total']} | {hit} | {item['latency_ms']:.1f} | {'；'.join(notes) or '—'} |"
        )
    lines += [
        "",
        "## 口径说明",
        "",
        "- 全部票据由 `eval/generate_cases.py` 生成，不包含任何真实个人或企业票据。",
        "- rule 模式完全离线：不读取 API Key，OCR 使用本机 RapidOCR，规则抽取与政策/风控引擎均为确定性逻辑。",
        "- `llm` 模式仅在配置 `LLM_API_KEY` 时运行；未配置时如实标记为未运行，不写入伪造指标。",
        "- 端到端一次通过要求预期决策一致、目标字段全部抽取正确、人工改值留痕符合预期；`blockers_ok` 表示预期规则键是否出现在命中键中，单独保留在逐用例 JSON 中。",
        "- 字段抽取准确率只统计每条用例 `expected.fields` 中的目标字段；人工改值/篡改用例以 AI 抽取快照作为比较基准。",
        "- 参考对照引擎模拟传统硬编码政策与简单查重逻辑，仅用于生成对照列，不参与线上处理。",
        "",
    ]
    return "\n".join(lines)


def build_report(results: list[dict[str, Any]], *, engine: str, mode: str, dataset_dir: Path, price_input: float, price_output: float) -> dict[str, Any]:
    category_counter = Counter(item["category"] for item in results)
    return {
        "project": "ReimburseGuard 智票风控 Agent",
        "engine": engine,
        "mode": mode,
        "status": "completed",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "llm_configured": bool(Settings.from_env().llm_api_key),
        },
        "dataset": {
            "path": str(dataset_dir),
            "total_cases": len(results),
            "categories": dict(category_counter),
            "evaluation_date": "2026-12-20",
        },
        "metrics": summarize(results, price_input=price_input, price_output=price_output),
        "cases": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ReimburseGuard 评测台")
    parser.add_argument("--mode", choices=["rule", "llm"], default="rule")
    parser.add_argument("--engine", choices=["reimburseguard", "reference"], default="reimburseguard")
    parser.add_argument("--cases", default=str(DEFAULT_CASES_DIR))
    parser.add_argument("--out-dir", default=str(ROOT))
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if args.mode == "llm" and not settings.llm_api_key:
        print("LLM 模式未运行：未配置 LLM_API_KEY。rule 模式可完全离线运行。", file=sys.stderr)
        return 2
    if args.mode == "llm" and args.engine == "reference":
        print("传统参考方案不支持 llm 模式。", file=sys.stderr)
        return 2

    cases_dir = Path(args.cases).resolve()
    cases = load_cases(cases_dir)
    if not cases:
        print(f"未在 {cases_dir} 找到评测用例。", file=sys.stderr)
        return 2
    price_input = float(os.getenv("EVAL_PRICE_INPUT_PER_M", "0") or 0)
    price_output = float(os.getenv("EVAL_PRICE_OUTPUT_PER_M", "0") or 0)
    results: list[dict[str, Any]] = []
    for case in cases:
        if args.engine == "reference":
            result = run_reference_case(case, cases_dir)
        else:
            result = run_improved_case(case, cases_dir, args.mode)
        results.append(result)
        print(
            f"[{result['id']}] expected={result['expected_decision']} actual={result['actual_decision']} "
            f"fields={result['fields_correct']}/{result['fields_total']} {'PASS' if result['e2e_success'] else 'FAIL'}",
            flush=True,
        )
    report = build_report(
        results,
        engine=args.engine,
        mode=args.mode,
        dataset_dir=cases_dir,
        price_input=price_input,
        price_output=price_output,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_name, md_name = OUTPUT_NAMES[args.engine]
    (out_dir / json_name).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / md_name).write_text(render_markdown(report), encoding="utf-8")
    print(f"wrote {out_dir / json_name} and {out_dir / md_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
