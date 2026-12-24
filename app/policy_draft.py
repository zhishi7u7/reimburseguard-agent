from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from .config import Settings
from .extraction import parse_llm_json
from .policy_engine import PolicyStore, RULE_EFFECTS, RULE_TYPES, normalize_rule
from .schemas import normalize_fields

CASE_DIR = Path(__file__).resolve().parent.parent / "eval" / "cases"

POLICY_DRAFT_SYSTEM_PROMPT = (
    "你是企业费用报销政策配置助手。请把政策文档转换为可执行规则 JSON，只输出 JSON 对象。"
    "顶层字段：name, version, notes, effective_from, effective_to, rules。"
    "rules 是数组，每个元素包含：rule_key, type, scope, condition, effect, message_template, clause_ref, priority, enabled。"
    f"type 只能取：{sorted(RULE_TYPES)}；effect 只能取：{sorted(RULE_EFFECTS)}。"
    "amount_limit 的 condition 使用 {limit, per}，per 取 transaction/night/day/person/person_day；"
    "category_threshold 使用 {threshold}；require_approval_over 使用 {amount}；"
    "submission_window_days 使用 {days}；risk_threshold 使用 {threshold}；"
    "allowed_categories 使用 {categories:[...]}；duplicate_policy 的 condition 可为空对象。"
    "scope 可使用 category, city_tier, grade 等字段；每条规则必须给出 clause_ref 和可读 message_template。"
    "只提取文档中明确写出的规则，不要编造阈值。"
)

_CN_AMOUNT = r"(\d+(?:\.\d+)?)"
_CLAUSE_RE = re.compile(r"第\s*[一二三四五六七八九十百0-9.．]+\s*条(?:[^。\n；;]{0,32})?")


def _num(value: str) -> float | int:
    number = float(value)
    return int(number) if number.is_integer() else number


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[。；;])|\n+", text) if part.strip()]


def _clause_for(sentence: str, index: int) -> str:
    match = _CLAUSE_RE.search(sentence)
    return match.group(0).strip() if match else f"文档提取条款 {index}"


def _effect_for(sentence: str, default: str = "warn") -> str:
    if any(word in sentence for word in ("拦截", "禁止", "不得", "驳回", "不可报销")):
        return "block"
    if any(word in sentence for word in ("专项审批", "审批", "批准")):
        return "require_approval"
    if any(word in sentence for word in ("提醒", "警告", "预警", "提示", "复核")):
        return "warn"
    return default


def _rule_key(base: str, used: set[str]) -> str:
    key = base
    index = 2
    while key in used:
        key = f"{base}_{index}"
        index += 1
    used.add(key)
    return key


def parse_policy_document_with_rules(text: str) -> dict[str, Any]:
    """Deterministic fallback parser for common Chinese expense policy clauses."""

    data = unicodedata.normalize("NFKC", text or "")
    rules: list[dict[str, Any]] = []
    used: set[str] = set()

    def add(rule: dict[str, Any]) -> None:
        rule["rule_key"] = _rule_key(rule["rule_key"], used)
        rules.append(rule)

    for index, sentence in enumerate(_sentences(data), start=1):
        compact = re.sub(r"\s+", " ", sentence)
        clause = _clause_for(compact, index)

        if "住宿" in compact:
            lodging = re.search(
                r"(?:一线城市[^。；;\n]{0,24}?(?:P5|P6)[^。；;\n]{0,20}?)?(?:超过|不超过|上限|标准)\s*"
                + _CN_AMOUNT
                + r"\s*元\s*/?\s*(?:晚|夜)",
                compact,
                flags=re.IGNORECASE,
            )
            if lodging and ("一线" in compact or "P5" in compact.upper() or "P6" in compact.upper()):
                add(
                    {
                        "rule_key": "lodging_first_tier_p5_p6",
                        "type": "amount_limit",
                        "scope": {"category": "差旅住宿", "city_tier": 1, "grade": ["P5", "P6"]},
                        "condition": {"limit": _num(lodging.group(1)), "per": "night"},
                        "effect": "block",
                        "message_template": f"一线城市 P5-P6 住宿超过 {lodging.group(1)} 元/晚",
                        "clause_ref": clause,
                        "priority": 96,
                        "enabled": True,
                    }
                )
                continue

        duplicate = re.search(r"重复(?:报销|票据|提交)", compact)
        if duplicate:
            add(
                {
                    "rule_key": "duplicate_expense",
                    "type": "duplicate_policy",
                    "scope": {},
                    "condition": {},
                    "effect": "block",
                    "message_template": "疑似重复报销",
                    "clause_ref": clause,
                    "priority": 110,
                    "enabled": True,
                }
            )

        allowed = re.search(r"(?:允许|可报销)(?:的)?(?:费用)?类别[：:]\s*([^\n。；;]+)", compact)
        if allowed:
            categories = [item.strip() for item in re.split(r"[、,，/|]", allowed.group(1)) if item.strip()]
            if categories:
                add(
                    {
                        "rule_key": "allowed_categories",
                        "type": "allowed_categories",
                        "scope": {},
                        "condition": {"categories": categories},
                        "effect": "block",
                        "message_template": "费用类别不在允许报销范围内",
                        "clause_ref": clause,
                        "priority": 92,
                        "enabled": True,
                    }
                )

        risk_match = re.search(r"风险(?:分|评分)?[^。；;\n]{0,14}?(?:达到|超过|≥|>=|不低于)\s*(\d+(?:\.\d+)?)", compact)
        if risk_match:
            add(
                {
                    "rule_key": "high_risk_threshold",
                    "type": "risk_threshold",
                    "scope": {},
                    "condition": {"threshold": _num(risk_match.group(1))},
                    "effect": "block",
                    "message_template": f"风险分达到阈值 {risk_match.group(1)}，必须人工复核",
                    "clause_ref": clause,
                    "priority": 108,
                    "enabled": True,
                }
            )
            continue

        approval = re.search(
            r"(?:总额|累计|合计|报销金额)[^。；;\n]{0,24}?(?:超过|达到|高于)\s*"
            + _CN_AMOUNT
            + r"\s*元[^。；;\n]{0,24}?(?:专项审批|审批|批准)",
            compact,
        )
        if approval:
            add(
                {
                    "rule_key": "total_approval_over",
                    "type": "require_approval_over",
                    "scope": {},
                    "condition": {"amount": _num(approval.group(1))},
                    "effect": "require_approval",
                    "message_template": f"报销总额超过 {approval.group(1)} 元需专项审批",
                    "clause_ref": clause,
                    "priority": 90,
                    "enabled": True,
                }
            )
            continue

        window = re.search(
            r"(?:超过|时限|期限|限)\s*(\d+)\s*(?:天|日)[^。；;\n]{0,18}?(?:提交|报销|申请)",
            compact,
        )
        if window:
            add(
                {
                    "rule_key": "submission_window_days",
                    "type": "submission_window_days",
                    "scope": {},
                    "condition": {"days": int(window.group(1))},
                    "effect": "warn",
                    "message_template": f"超过 {window.group(1)} 天提交时限",
                    "clause_ref": clause,
                    "priority": 70,
                    "enabled": True,
                }
            )
            continue

        single = re.search(
            r"(?:单笔|单张|单次|每笔)[^。；;\n]{0,28}?(?:超过|达到|高于|>)\s*"
            + _CN_AMOUNT
            + r"\s*(?:元|人民币|块)",
            compact,
        )
        if single:
            effect = _effect_for(compact, default="block")
            add(
                {
                    "rule_key": "single_amount_limit",
                    "type": "amount_limit",
                    "scope": {},
                    "condition": {"limit": _num(single.group(1)), "per": "transaction"},
                    "effect": effect if effect != "require_approval" else "block",
                    "message_template": f"单笔金额超过 {single.group(1)} 元",
                    "clause_ref": clause,
                    "priority": 100,
                    "enabled": True,
                }
            )
            continue

        category = None
        for name in ("餐饮", "交通出行", "差旅住宿", "办公/云服务", "住宿", "交通", "办公"):
            if name in compact:
                category = {"住宿": "差旅住宿", "交通": "交通出行", "办公": "办公/云服务"}.get(name, name)
                break
        if category:
            threshold = re.search(
                r"(?:超过|达到|高于|阈值|标准|超过建议阈值)\s*" + _CN_AMOUNT + r"\s*元",
                compact,
            )
            if threshold:
                effect = "warn" if any(word in compact for word in ("提醒", "警告", "预警", "建议", "补充")) else _effect_for(compact, default="warn")
                add(
                    {
                        "rule_key": f"{category.replace('/', '_')}_category_threshold",
                        "type": "category_threshold",
                        "scope": {"category": category},
                        "condition": {"threshold": _num(threshold.group(1))},
                        "effect": effect,
                        "message_template": f"{category} 类金额超过阈值 {threshold.group(1)} 元",
                        "clause_ref": clause,
                        "priority": 80,
                        "enabled": True,
                    }
                )

    # Keep one rule per rule_key/type combination; later identical detections merge.
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for rule in rules:
        deduped[(rule["rule_key"], rule["type"])] = rule
    return {
        "name": "政策文档导入草稿",
        "version": "1.0.0",
        "notes": "由政策文档自动提取生成，人工核对后方可激活",
        "effective_from": None,
        "effective_to": None,
        "rules": list(deduped.values()),
    }


def _validate_draft_rules(raw_rules: list[Any]) -> tuple[list[dict[str, Any]], list[str]]:
    rules: list[dict[str, Any]] = []
    warnings: list[str] = []
    used_keys: set[str] = set()
    for index, raw in enumerate(raw_rules or [], start=1):
        try:
            rule = normalize_rule(raw)
        except Exception as exc:
            warnings.append(f"第 {index} 条规则校验失败：{exc}")
            continue
        key = rule["rule_key"]
        if key in used_keys:
            base = key
            suffix = 2
            while key in used_keys:
                key = f"{base}_{suffix}"
                suffix += 1
            rule["rule_key"] = key
        used_keys.add(key)
        rule.pop("policy_id", None)
        rule.pop("id", None)
        rules.append(rule)
    return rules, warnings


def _llm_policy_draft(text: str, settings: Settings) -> tuple[dict[str, Any] | None, list[str]]:
    from openai import OpenAI

    from .llm import build_llm_request_options, create_chat_completion_with_retry, record_llm_usage

    client = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url or None)
    messages = [
        {"role": "system", "content": POLICY_DRAFT_SYSTEM_PROMPT},
        {"role": "user", "content": text[:16000]},
    ]
    options = build_llm_request_options(settings, messages)
    response = create_chat_completion_with_retry(client, options)
    record_llm_usage(response)
    content = response.choices[0].message.content or "{}"
    payload = parse_llm_json(content)
    if not isinstance(payload, dict):
        return None, ["LLM 返回的政策草稿不是对象"]
    raw_rules = payload.get("rules") or []
    rules, warnings = _validate_draft_rules(raw_rules if isinstance(raw_rules, list) else [])
    if not rules:
        return None, warnings + ["LLM 未生成可执行规则"]
    return {
        "name": str(payload.get("name") or "政策文档导入草稿").strip(),
        "version": str(payload.get("version") or "1.0.0").strip(),
        "notes": str(payload.get("notes") or "由 LLM 从政策文档提取，人工核对后方可激活").strip(),
        "effective_from": payload.get("effective_from") or None,
        "effective_to": payload.get("effective_to") or None,
        "rules": rules,
    }, warnings


def build_policy_draft(
    text: str,
    *,
    filename: str,
    settings: Settings,
    name: str = "",
    version: str = "",
    source_doc: str = "",
) -> dict[str, Any]:
    """Build an unpersisted policy draft from YAML/JSON or a policy document."""

    raw = (text or "").strip()
    if not raw:
        return {"draft": None, "parser": "empty", "warnings": ["政策文档未提取到文本"]}
    suffix = Path(filename or "").suffix.lower()
    if suffix in {".yaml", ".yml", ".json"}:
        try:
            if suffix == ".json":
                payload = json.loads(raw)
            else:
                import yaml

                payload = yaml.safe_load(raw)
            if not isinstance(payload, dict):
                raise ValueError("顶层必须是对象")
            rules, warnings = _validate_draft_rules(payload.get("rules") or [])
            draft = {
                "name": str(payload.get("name") or name or "政策文档导入草稿").strip(),
                "version": str(payload.get("version") or version or "1.0.0").strip(),
                "notes": str(payload.get("notes") or "由结构化政策文件导入，人工核对后方可激活").strip(),
                "effective_from": payload.get("effective_from") or None,
                "effective_to": payload.get("effective_to") or None,
                "rules": rules,
            }
            return {"draft": draft if rules else None, "parser": "structured", "warnings": warnings}
        except Exception as exc:
            return {"draft": None, "parser": "structured", "warnings": [f"政策文件解析失败：{exc}"]}

    warnings: list[str] = []
    parser = "rules"
    draft: dict[str, Any] | None = None
    if settings.llm_api_key:
        try:
            draft, warnings = _llm_policy_draft(raw, settings)
            if draft:
                parser = "llm"
        except Exception as exc:
            warnings.append(f"LLM 解析不可用，已切换规则解析：{exc}")
    if not draft:
        draft = parse_policy_document_with_rules(raw)
        rules, rule_warnings = _validate_draft_rules(draft["rules"])
        draft["rules"] = rules
        warnings.extend(rule_warnings)
        if not rules:
            warnings.append("未识别到可执行政策条款，请检查文档或手工新增规则")
    if name.strip():
        draft["name"] = name.strip()
    if version.strip():
        draft["version"] = version.strip()
    draft["source_doc"] = source_doc or filename or "policy-document"
    draft["notes"] = str(draft.get("notes") or "由政策文档自动提取生成，人工核对后方可激活")
    return {"draft": draft if draft.get("rules") else None, "parser": parser, "warnings": warnings}


def suggest_next_version(version: str) -> str:
    parts = str(version or "1.0.0").split(".")
    if len(parts) == 3 and parts[2].isdigit():
        parts[2] = str(int(parts[2]) + 1)
        return ".".join(parts)
    return f"{version or '1.0.0'}.1"


def diff_policies(base: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    base_rules = {rule["rule_key"]: rule for rule in base.get("rules") or []}
    target_rules = {rule["rule_key"]: rule for rule in target.get("rules") or []}
    fields = ("type", "scope", "condition", "effect", "message_template", "clause_ref", "priority", "enabled")
    added = [target_rules[key] for key in sorted(target_rules.keys() - base_rules.keys())]
    removed = [base_rules[key] for key in sorted(base_rules.keys() - target_rules.keys())]
    changed: list[dict[str, Any]] = []
    for key in sorted(base_rules.keys() & target_rules.keys()):
        before, after = base_rules[key], target_rules[key]
        diffs = {
            field: {"before": before.get(field), "after": after.get(field)}
            for field in fields
            if before.get(field) != after.get(field)
        }
        if diffs:
            changed.append({"rule_key": key, "changes": diffs})
    meta_fields = ("name", "version", "effective_from", "effective_to", "notes")
    meta_changes = {
        field: {"before": base.get(field), "after": target.get(field)}
        for field in meta_fields
        if base.get(field) != target.get(field)
    }
    return {
        "base": {"id": base.get("id"), "name": base.get("name"), "version": base.get("version")},
        "target": {"id": target.get("id"), "name": target.get("name"), "version": target.get("version")},
        "meta_changes": meta_changes,
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len((base_rules.keys() & target_rules.keys())) - len(changed),
    }


def _case_context(case: dict[str, Any]) -> dict[str, Any]:
    context = dict(case.get("context") or {})
    employee = case.get("employee") or {}
    context.setdefault("employee_id", employee.get("id") or "")
    context.setdefault("grade", employee.get("grade") or "")
    if employee.get("city_tier") is not None:
        context.setdefault("city_tier", employee.get("city_tier"))
    return context


def replay_policy_change(
    policy_store: PolicyStore,
    base_policy_id: str,
    target_policy_id: str,
    *,
    cases_dir: Path | str | None = None,
    documents: list[dict[str, Any]] | None = None,
    max_items: int = 100,
) -> dict[str, Any]:
    """Replay two policy versions over synthetic cases or stored documents."""

    from .policy_engine import evaluate_policy_rules

    base = policy_store.get_policy(base_policy_id)
    target = policy_store.get_policy(target_policy_id)
    items: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
    if documents is not None:
        for doc in documents:
            items.append(
                (
                    str(doc.get("id") or ""),
                    str(doc.get("filename") or doc.get("id") or ""),
                    normalize_fields(doc.get("fields") or {}),
                    {
                        "evaluation_date": doc.get("evaluation_date"),
                        "grade": doc.get("employee_grade") or "",
                        "city_tier": doc.get("city_tier"),
                        "employee_id": doc.get("employee_id") or "",
                        "nights": doc.get("nights"),
                        "days": doc.get("days"),
                        "person_count": doc.get("person_count"),
                        "total_reimbursement_amount": doc.get("total_reimbursement_amount"),
                        "duplicate_of": doc.get("duplicate_of"),
                    },
                )
            )
        source = "documents"
    else:
        directory = Path(cases_dir) if cases_dir else CASE_DIR
        for path in sorted(directory.glob("*.json")):
            try:
                case = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            fields = normalize_fields((case.get("expected") or {}).get("fields") or {})
            items.append((str(case.get("id") or path.stem), str(case.get("description") or ""), fields, _case_context(case)))
        source = "eval_cases"

    transitions: Counter[str] = Counter()
    changed: list[dict[str, Any]] = []
    stable = 0
    for case_id, label, fields, context in items:
        before = evaluate_policy_rules(base, fields, context)
        after = evaluate_policy_rules(target, fields, context)
        before_status, after_status = before.get("status", "pass"), after.get("status", "pass")
        before_keys = sorted(item.get("rule_key") for item in before.get("matched_rules") or [])
        after_keys = sorted(item.get("rule_key") for item in after.get("matched_rules") or [])
        if before_status == after_status and before_keys == after_keys:
            stable += 1
            continue
        transitions[f"{before_status}->{after_status}"] += 1
        if len(changed) < max_items:
            changed.append(
                {
                    "id": case_id,
                    "label": label,
                    "before_status": before_status,
                    "after_status": after_status,
                    "before_rules": before_keys,
                    "after_rules": after_keys,
                    "before_blockers": before.get("blockers") or [],
                    "after_warnings": after.get("warnings") or [],
                    "after_blockers": after.get("blockers") or [],
                }
            )
    return {
        "base": {"id": base["id"], "name": base["name"], "version": base["version"]},
        "target": {"id": target["id"], "name": target["name"], "version": target["version"]},
        "source": source,
        "total": len(items),
        "changed_count": len(items) - stable,
        "unchanged_count": stable,
        "transitions": dict(sorted(transitions.items())),
        "changed_cases": changed,
        "diff": diff_policies(base, target),
    }
