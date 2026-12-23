from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from .clock import business_today, now_iso
from .schemas import normalize_fields, parse_number


RULE_TYPES = {
    "amount_limit",
    "category_threshold",
    "require_approval_over",
    "submission_window_days",
    "duplicate_policy",
    "allowed_categories",
    "risk_threshold",
}
RULE_EFFECTS = {"block", "warn", "require_approval"}
POLICY_STATUSES = {"draft", "active", "archived"}
DEFAULT_POLICY_PATH = Path(__file__).resolve().parent.parent / "policies" / "default_policy.yaml"


class PolicyValidationError(ValueError):
    pass


class PolicyConflictError(ValueError):
    pass


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def load_default_policy(path: Path | None = None) -> dict[str, Any]:
    policy_path = Path(path) if path else DEFAULT_POLICY_PATH
    with policy_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    if not isinstance(raw, dict):
        raise PolicyValidationError("政策 YAML 必须是对象")
    rules = raw.get("rules") or []
    if not isinstance(rules, list):
        raise PolicyValidationError("政策 rules 必须是列表")
    policy = {
        "id": str(raw.get("id") or f"policy-default-{uuid.uuid4().hex[:8]}"),
        "name": str(raw.get("name") or "默认费用报销政策"),
        "version": str(raw.get("version") or "1.0.0"),
        "status": str(raw.get("status") or "active"),
        "effective_from": _date_text(raw.get("effective_from")),
        "effective_to": _date_text(raw.get("effective_to")),
        "source_doc": str(raw.get("source_doc") or str(policy_path)),
        "notes": str(raw.get("notes") or "").strip(),
        "created_at": now_iso(),
        "rules": [],
    }
    for index, rule in enumerate(rules):
        normalized = normalize_rule(rule, policy_id=policy["id"])
        normalized.setdefault("id", str(rule.get("id") or f"{policy['id']}-r{index + 1:02d}"))
        policy["rules"].append(normalized)
    return policy


def _date_text(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (date, datetime)):
        return value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
    return str(value).strip() or None


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def normalize_rule(rule: dict[str, Any], *, policy_id: str | None = None) -> dict[str, Any]:
    if not isinstance(rule, dict):
        raise PolicyValidationError("规则必须是对象")
    rule_type = str(rule.get("type") or "").strip()
    if rule_type not in RULE_TYPES:
        raise PolicyValidationError(f"不支持的规则类型：{rule_type or '<empty>'}")
    effect = str(rule.get("effect") or "warn").strip()
    if effect not in RULE_EFFECTS:
        raise PolicyValidationError(f"不支持的规则效果：{effect}")
    rule_key = str(rule.get("rule_key") or rule.get("id") or f"rule_{uuid.uuid4().hex[:8]}").strip()
    if not rule_key:
        raise PolicyValidationError("rule_key 不能为空")
    scope = rule.get("scope") or {}
    condition = rule.get("condition") or {}
    if isinstance(scope, str):
        scope = json.loads(scope)
    if isinstance(condition, str):
        condition = json.loads(condition)
    if not isinstance(scope, dict) or not isinstance(condition, dict):
        raise PolicyValidationError("scope 与 condition 必须是 JSON 对象")
    try:
        priority = int(rule.get("priority", 50))
    except (TypeError, ValueError) as exc:
        raise PolicyValidationError("priority 必须是整数") from exc
    clause_ref = str(rule.get("clause_ref") or "").strip()
    if not clause_ref:
        raise PolicyValidationError("clause_ref 不能为空")
    if rule_type == "allowed_categories" and not condition.get("categories"):
        raise PolicyValidationError("allowed_categories 需要 condition.categories")
    if rule_type in {"amount_limit", "category_threshold", "require_approval_over", "risk_threshold"}:
        numeric_key = {"amount_limit": "limit", "category_threshold": "threshold", "require_approval_over": "amount", "risk_threshold": "threshold"}[rule_type]
        try:
            numeric_value = float(condition.get(numeric_key))
        except (TypeError, ValueError) as exc:
            raise PolicyValidationError(f"{rule_type} 需要数值 condition.{numeric_key}") from exc
        condition = {**condition, numeric_key: numeric_value}
    if rule_type == "submission_window_days":
        try:
            condition = {**condition, "days": int(condition.get("days"))}
        except (TypeError, ValueError) as exc:
            raise PolicyValidationError("submission_window_days 需要整数 condition.days") from exc
    if rule_type == "amount_limit":
        per = str(condition.get("per") or "transaction")
        if per not in {"transaction", "night", "day", "person", "person_day"}:
            raise PolicyValidationError(f"不支持的 amount_limit per：{per}")
        condition = {**condition, "per": per}
    return {
        "id": str(rule.get("id") or f"rule_{uuid.uuid4().hex[:10]}"),
        "policy_id": policy_id or rule.get("policy_id"),
        "rule_key": rule_key,
        "type": rule_type,
        "scope": scope,
        "condition": condition,
        "effect": effect,
        "message_template": str(rule.get("message_template") or rule.get("message") or rule_key),
        "clause_ref": clause_ref,
        "priority": priority,
        "enabled": bool(rule.get("enabled", True)),
    }


def _normalized_token(value: Any) -> str:
    return re.sub(r"[\s,，、/]+", "", str(value or "")).lower()


def _values(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def match_scope(scope: dict[str, Any], fields: dict[str, Any], context: dict[str, Any]) -> tuple[bool, int]:
    """Return whether a rule scope applies and its specificity score."""

    if not scope:
        return True, 0
    specificity = 0
    for key, expected in scope.items():
        if expected in (None, "", []):
            continue
        actual = fields.get(key) if key in fields else context.get(key)
        if key == "category":
            allowed = {_normalized_token(item) for item in _values(expected)}
            if _normalized_token(actual) not in allowed:
                return False, 0
        elif key == "city_tier":
            allowed = {str(item) for item in _values(expected)}
            if str(actual if actual not in (None, "") else "") not in allowed:
                return False, 0
        elif key in {"grade", "employee_grade"}:
            allowed = {str(item).strip().upper() for item in _values(expected)}
            if str(actual or "").strip().upper() not in allowed:
                return False, 0
        elif key == "reimbursement_mode":
            allowed = {str(item).strip().lower() for item in _values(expected)}
            if str(actual or "").strip().lower() not in allowed:
                return False, 0
        elif key == "employee_id":
            allowed = {str(item).strip() for item in _values(expected)}
            if str(actual or "").strip() not in allowed:
                return False, 0
        else:
            allowed = {_normalized_token(item) for item in _values(expected)}
            if _normalized_token(actual) not in allowed:
                return False, 0
        specificity += 1 + (len(_values(expected)) - 1) * 0
    return True, specificity


def _scope_and_condition_specificity(rule: dict[str, Any], scope_specificity: int) -> int:
    condition = rule.get("condition") or {}
    extra = 0
    if rule.get("type") == "amount_limit" and condition.get("per") not in (None, "transaction"):
        extra += 1
    if rule.get("type") == "category_threshold" and condition.get("category"):
        extra += 1
    return scope_specificity + extra


def _infer_nights(fields: dict[str, Any], context: dict[str, Any], total: float) -> float:
    for key in ("nights", "room_nights"):
        value = context.get(key)
        if value is not None:
            try:
                nights = float(value)
                if nights > 0:
                    return nights
            except (TypeError, ValueError):
                pass
    inferred = 0.0
    for item in fields.get("line_items") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if any(marker in name for marker in ("晚", "夜", "住宿", "房")):
            number = parse_number(item.get("quantity"))
            if number and number > 0:
                inferred += number
    return inferred if inferred > 0 else 1.0


def _positive_context_number(context: dict[str, Any], keys: tuple[str, ...], default: float = 1.0) -> float:
    for key in keys:
        value = context.get(key)
        if value is not None:
            try:
                number = float(value)
                if number > 0:
                    return number
            except (TypeError, ValueError):
                pass
    return default


def _safe_format(template: str, values: dict[str, Any]) -> str:
    try:
        return template.format_map(values)
    except (KeyError, ValueError, IndexError):
        return template


def _as_float(value: Any, default: float = 0.0) -> float:
    number = parse_number(value)
    return default if number is None else float(number)


def _result(status: str, *, policy: dict[str, Any] | None, matched: list[dict[str, Any]], blockers: list[str], warnings: list[str], explanations: list[str], approvals: list[str], eval_date: str) -> dict[str, Any]:
    return {
        "status": status,
        "blockers": _dedupe(blockers),
        "warnings": _dedupe(warnings),
        "explanations": _dedupe(explanations),
        "matched_rules": matched,
        "required_approvals": _dedupe(approvals),
        "requires_approval": bool(approvals),
        "policy_id": (policy or {}).get("id"),
        "policy_version": (policy or {}).get("version"),
        "version": (policy or {}).get("version"),
        "policy_name": (policy or {}).get("name"),
        "policy_status": (policy or {}).get("status"),
        "evaluated_at": eval_date,
    }


def evaluate_policy_rules(
    policy: dict[str, Any] | None,
    fields: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a policy dictionary and return the structured policy result."""

    data = normalize_fields(fields)
    ctx = dict(context or {})
    eval_date_obj = _parse_date(ctx.get("evaluation_date")) or business_today()
    eval_date = eval_date_obj.isoformat()
    if not policy or policy.get("status") == "archived":
        return _result("pass", policy=policy, matched=[], blockers=[], warnings=[], explanations=[], approvals=[], eval_date=eval_date)
    effective_from = _parse_date(policy.get("effective_from"))
    effective_to = _parse_date(policy.get("effective_to"))
    if (effective_from and eval_date_obj < effective_from) or (effective_to and eval_date_obj > effective_to):
        return _result("pass", policy=policy, matched=[], blockers=[], warnings=[], explanations=[f"政策 {policy.get('name')} 在 {eval_date} 不在有效期内"], approvals=[], eval_date=eval_date)

    total = float(data.get("total_amount") or 0.0)
    candidates: list[dict[str, Any]] = []
    for rule in sorted(policy.get("rules") or [], key=lambda item: (-int(item.get("priority", 0)), str(item.get("rule_key") or ""))):
        if not rule.get("enabled", True):
            continue
        scope_ok, scope_specificity = match_scope(rule.get("scope") or {}, data, ctx)
        if not scope_ok:
            continue
        rule_type = rule.get("type")
        condition = rule.get("condition") or {}
        hit = False
        detail = ""
        values: dict[str, Any] = {
            "category": data.get("category") or "",
            "seller_name": data.get("seller_name") or "",
            "total_amount": total,
            "risk_score": _as_float((ctx.get("risk_result") or {}).get("risk_score", (ctx.get("risk_result") or {}).get("score", 0))),
        }
        if rule_type == "amount_limit":
            limit = float(condition.get("limit") or 0.0)
            per = str(condition.get("per") or "transaction")
            divisor = 1.0
            if per == "night":
                divisor = _infer_nights(data, ctx, total)
            elif per == "day":
                divisor = _positive_context_number(ctx, ("days", "trip_days"), 1.0)
            elif per == "person":
                divisor = _positive_context_number(ctx, ("person_count", "persons"), 1.0)
            elif per == "person_day":
                divisor = _positive_context_number(ctx, ("days", "trip_days"), 1.0) * _positive_context_number(ctx, ("person_count", "persons"), 1.0)
            actual = total / max(divisor, 1e-9)
            hit = actual > limit + 1e-9
            values.update({"limit": limit, "actual": actual, "per": per, "nights": divisor})
            detail = _safe_format(str(rule.get("message_template") or ""), values)
        elif rule_type == "category_threshold":
            threshold = float(condition.get("threshold") or 0.0)
            hit = total > threshold + 1e-9
            values.update({"threshold": threshold, "actual": total})
            detail = _safe_format(str(rule.get("message_template") or ""), values)
        elif rule_type == "require_approval_over":
            threshold = float(condition.get("amount") or condition.get("threshold") or 0.0)
            amount = _as_float(ctx.get("total_reimbursement_amount"), total) if ctx.get("total_reimbursement_amount") is not None else total
            hit = amount > threshold + 1e-9
            values.update({"threshold": threshold, "actual": amount})
            detail = _safe_format(str(rule.get("message_template") or ""), values)
        elif rule_type == "submission_window_days":
            issue_date = _parse_date(data.get("issue_date"))
            days_limit = int(condition.get("days") or 0)
            if issue_date is not None:
                overdue = (eval_date_obj - issue_date).days - days_limit
                hit = overdue > 0
                values.update({"days": days_limit, "overdue_days": max(overdue, 0), "issue_date": issue_date.isoformat()})
                if hit:
                    detail = _safe_format(str(rule.get("message_template") or ""), values)
        elif rule_type == "duplicate_policy":
            risk_result = ctx.get("risk_result") or {}
            flags = risk_result.get("flags") or {}
            duplicate_of = ctx.get("duplicate_of") or flags.get("duplicate_of")
            hit = bool(
                duplicate_of
                or flags.get("duplicate_invoice_number")
                or flags.get("duplicate_fingerprint")
                or flags.get("duplicate_file_sha256")
            )
            if hit:
                detail = _safe_format(str(rule.get("message_template") or ""), values)
                ctx["_duplicate_of_for_explanation"] = duplicate_of
        elif rule_type == "allowed_categories":
            allowed = {_normalized_token(item) for item in condition.get("categories") or []}
            category = data.get("category") or ""
            hit = bool(category) and _normalized_token(category) not in allowed
            detail = _safe_format(str(rule.get("message_template") or ""), values)
        elif rule_type == "risk_threshold":
            threshold = float(condition.get("threshold") or 0.0)
            hit = values["risk_score"] >= threshold
            values.update({"threshold": threshold})
            detail = _safe_format(str(rule.get("message_template") or ""), values)
        if not hit:
            continue
        candidates.append(
            {
                "rule_id": rule.get("id") or "",
                "rule_key": rule.get("rule_key") or "",
                "type": rule_type,
                "effect": rule.get("effect") or "warn",
                "clause_ref": rule.get("clause_ref") or "",
                "detail": detail or str(rule.get("rule_key") or rule_type),
                "priority": int(rule.get("priority", 0)),
                "scope": rule.get("scope") or {},
                "condition": condition,
                "specificity": _scope_and_condition_specificity(rule, scope_specificity),
                "enabled": True,
            }
        )

    # Overlapping rules of the same semantic check: the most specific rule wins,
    # then priority; independent checks (e.g. total limit vs per-night lodging)
    # are evaluated separately.
    buckets: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for candidate in candidates:
        rule_type = str(candidate["type"])
        per = str((candidate.get("condition") or {}).get("per") or "transaction")
        if rule_type == "amount_limit":
            bucket_key = (rule_type, per)
        elif rule_type == "category_threshold":
            bucket_key = (rule_type, _normalized_token(data.get("category") or ""))
        else:
            bucket_key = (rule_type,)
        buckets.setdefault(bucket_key, []).append(candidate)
    winners: list[dict[str, Any]] = []
    for bucket in buckets.values():
        bucket.sort(key=lambda item: (-int(item["specificity"]), -int(item["priority"]), str(item["rule_id"])))
        winners.append(bucket[0])
    winners.sort(key=lambda item: (-int(item["priority"]), -int(item["specificity"]), str(item["rule_key"])))

    blockers: list[str] = []
    warnings: list[str] = []
    explanations: list[str] = []
    approvals: list[str] = []
    for winner in winners:
        effect = winner["effect"]
        detail = winner["detail"]
        if effect == "block":
            blockers.append(detail)
        elif effect == "require_approval":
            warnings.append(detail)
            approvals.append(detail)
        else:
            warnings.append(detail)
        if winner["type"] == "duplicate_policy" and ctx.get("_duplicate_of_for_explanation"):
            explanations.append(f"当前票据与历史记录 {ctx['_duplicate_of_for_explanation']} 命中重复规则")
        elif effect == "require_approval":
            explanations.append(f"需专项审批：{winner['clause_ref']}")
    status = "blocked" if blockers else "warning" if warnings else "pass"
    return _result(status, policy=policy, matched=winners, blockers=blockers, warnings=warnings, explanations=explanations, approvals=approvals, eval_date=eval_date)


class PolicyStore:
    """SQLite-backed policy repository with idempotent migration."""

    def __init__(self, database_path: Path, default_policy_path: Path | None = None):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.default_policy_path = Path(default_policy_path) if default_policy_path else DEFAULT_POLICY_PATH
        self._lock = threading.Lock()
        self._ensure_schema()
        self.ensure_seeded()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self.connect() as conn:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(policy_rules)").fetchall()}
            if columns and "policy_id" not in columns:
                legacy_exists = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'legacy_policy_rules'"
                ).fetchone()
                if legacy_exists:
                    conn.execute("DROP TABLE legacy_policy_rules")
                conn.execute("ALTER TABLE policy_rules RENAME TO legacy_policy_rules")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS policies (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    effective_from TEXT,
                    effective_to TEXT,
                    source_doc TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS policy_rules (
                    id TEXT PRIMARY KEY,
                    policy_id TEXT NOT NULL,
                    rule_key TEXT NOT NULL,
                    type TEXT NOT NULL,
                    scope_json TEXT NOT NULL DEFAULT '{}',
                    condition_json TEXT NOT NULL DEFAULT '{}',
                    effect TEXT NOT NULL,
                    message_template TEXT NOT NULL,
                    clause_ref TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 50,
                    enabled INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS policy_evaluations (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    policy_id TEXT,
                    policy_version TEXT,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    clauses_json TEXT NOT NULL DEFAULT '[]',
                    result_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_policy_rules_policy_id ON policy_rules(policy_id);
                CREATE INDEX IF NOT EXISTS idx_policy_evaluations_document_id ON policy_evaluations(document_id);
                """
            )

    def ensure_seeded(self) -> None:
        with self.connect() as conn:
            count = conn.execute("SELECT COUNT(*) AS count FROM policies").fetchone()["count"]
        if count:
            return
        policy = load_default_policy(self.default_policy_path)
        policy["status"] = "active"
        self._insert_policy(policy)

    def _insert_policy(self, policy: dict[str, Any]) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO policies (id, name, version, status, effective_from, effective_to, source_doc, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    policy["id"],
                    policy["name"],
                    str(policy["version"]),
                    policy["status"],
                    policy.get("effective_from"),
                    policy.get("effective_to"),
                    policy.get("source_doc") or "",
                    policy.get("notes") or "",
                    policy.get("created_at") or now_iso(),
                ),
            )
            for rule in policy.get("rules") or []:
                normalized = normalize_rule(rule, policy_id=policy["id"])
                self._insert_rule(conn, policy["id"], normalized)

    def _insert_rule(self, conn: sqlite3.Connection, policy_id: str, rule: dict[str, Any]) -> None:
        conn.execute(
            """
            INSERT INTO policy_rules (
                id, policy_id, rule_key, type, scope_json, condition_json, effect,
                message_template, clause_ref, priority, enabled
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rule["id"],
                policy_id,
                rule["rule_key"],
                rule["type"],
                json.dumps(rule.get("scope") or {}, ensure_ascii=False),
                json.dumps(rule.get("condition") or {}, ensure_ascii=False),
                rule["effect"],
                rule.get("message_template") or "",
                rule.get("clause_ref") or "",
                int(rule.get("priority", 50)),
                1 if rule.get("enabled", True) else 0,
            ),
        )

    def list_policies(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM policies ORDER BY created_at DESC, rowid DESC").fetchall()
        return [self._policy_from_row(row) for row in rows]

    def get_policy(self, policy_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
        if not row:
            raise KeyError(policy_id)
        return self._policy_from_row(row)

    def get_active_policy(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM policies WHERE status = 'active' ORDER BY created_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
        return self._policy_from_row(row) if row else None

    def create_policy(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        version = str(payload.get("version") or "").strip()
        if not name or not version:
            raise PolicyValidationError("name 与 version 不能为空")
        policy_id = str(payload.get("id") or f"policy-{uuid.uuid4().hex[:10]}")
        policy = {
            "id": policy_id,
            "name": name,
            "version": version,
            "status": "draft",
            "effective_from": _date_text(payload.get("effective_from")),
            "effective_to": _date_text(payload.get("effective_to")),
            "source_doc": str(payload.get("source_doc") or "manual"),
            "notes": str(payload.get("notes") or ""),
            "created_at": now_iso(),
            "rules": [],
        }
        if policy["effective_from"] and policy["effective_to"] and policy["effective_from"] > policy["effective_to"]:
            raise PolicyValidationError("effective_from 不能晚于 effective_to")
        with self._lock, self.connect() as conn:
            duplicate = conn.execute(
                "SELECT id FROM policies WHERE name = ? AND version = ?", (name, version)
            ).fetchone()
            if duplicate:
                raise PolicyConflictError(f"政策 {name} v{version} 已存在")
            conn.execute(
                """
                INSERT INTO policies (id, name, version, status, effective_from, effective_to, source_doc, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    policy_id, name, version, "draft", policy["effective_from"], policy["effective_to"],
                    policy["source_doc"], policy["notes"], policy["created_at"],
                ),
            )
            for raw_rule in payload.get("rules") or []:
                normalized = normalize_rule(raw_rule, policy_id=policy_id)
                self._insert_rule(conn, policy_id, normalized)
        return self.get_policy(policy_id)

    def update_policy(self, policy_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        current = self.get_policy(policy_id)
        if current["status"] == "archived":
            raise PolicyConflictError("已归档政策不可编辑，请先复制为新版本")
        name = str(payload.get("name") or current["name"]).strip()
        version = str(payload.get("version") or current["version"]).strip()
        effective_from = _date_text(payload["effective_from"]) if "effective_from" in payload else current.get("effective_from")
        effective_to = _date_text(payload["effective_to"]) if "effective_to" in payload else current.get("effective_to")
        if effective_from and effective_to and effective_from > effective_to:
            raise PolicyValidationError("effective_from 不能晚于 effective_to")
        source_doc = str(payload.get("source_doc", current.get("source_doc") or ""))
        notes = str(payload.get("notes", current.get("notes") or ""))
        with self._lock, self.connect() as conn:
            duplicate = conn.execute(
                "SELECT id FROM policies WHERE name = ? AND version = ? AND id != ?", (name, version, policy_id)
            ).fetchone()
            if duplicate:
                raise PolicyConflictError(f"政策 {name} v{version} 已存在")
            conn.execute(
                """
                UPDATE policies SET name = ?, version = ?, effective_from = ?, effective_to = ?,
                    source_doc = ?, notes = ? WHERE id = ?
                """,
                (name, version, effective_from, effective_to, source_doc, notes, policy_id),
            )
        return self.get_policy(policy_id)

    def activate_policy(self, policy_id: str) -> dict[str, Any]:
        current = self.get_policy(policy_id)
        if not current.get("rules") and current["status"] == "draft":
            raise PolicyValidationError("草稿政策至少需要一条规则才能激活")
        with self._lock, self.connect() as conn:
            conn.execute("UPDATE policies SET status = 'archived' WHERE status = 'active' AND id != ?", (policy_id,))
            conn.execute("UPDATE policies SET status = 'active' WHERE id = ?", (policy_id,))
        return self.get_policy(policy_id)

    def archive_policy(self, policy_id: str) -> dict[str, Any]:
        current = self.get_policy(policy_id)
        if current["status"] == "active":
            raise PolicyConflictError("当前生效政策不可直接归档，请先激活其他版本")
        with self._lock, self.connect() as conn:
            conn.execute("UPDATE policies SET status = 'archived' WHERE id = ?", (policy_id,))
        return self.get_policy(policy_id)

    def add_rule(self, policy_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        policy = self.get_policy(policy_id)
        if policy["status"] == "archived":
            raise PolicyConflictError("已归档政策不可新增规则")
        rule = normalize_rule({**payload, "id": payload.get("id") or f"rule-{uuid.uuid4().hex[:10]}"}, policy_id=policy_id)
        with self._lock, self.connect() as conn:
            exists = conn.execute(
                "SELECT id FROM policy_rules WHERE policy_id = ? AND rule_key = ?", (policy_id, rule["rule_key"])
            ).fetchone()
            if exists:
                raise PolicyConflictError(f"规则键 {rule['rule_key']} 已存在")
            self._insert_rule(conn, policy_id, rule)
        return self.get_rule(rule["id"])

    def get_rule(self, rule_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM policy_rules WHERE id = ?", (rule_id,)).fetchone()
        if not row:
            raise KeyError(rule_id)
        return self._rule_from_row(row)

    def update_rule(self, policy_id: str, rule_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        policy = self.get_policy(policy_id)
        if policy["status"] == "archived":
            raise PolicyConflictError("已归档政策不可编辑规则")
        existing = self.get_rule(rule_id)
        if existing["policy_id"] != policy_id:
            raise KeyError(rule_id)
        merged = {
            "id": rule_id,
            "rule_key": payload.get("rule_key", existing["rule_key"]),
            "type": payload.get("type", existing["type"]),
            "scope": payload.get("scope", existing["scope"]),
            "condition": payload.get("condition", existing["condition"]),
            "effect": payload.get("effect", existing["effect"]),
            "message_template": payload.get("message_template", existing["message_template"]),
            "clause_ref": payload.get("clause_ref", existing["clause_ref"]),
            "priority": payload.get("priority", existing["priority"]),
            "enabled": payload.get("enabled", existing["enabled"]),
        }
        rule = normalize_rule(merged, policy_id=policy_id)
        with self._lock, self.connect() as conn:
            duplicate = conn.execute(
                "SELECT id FROM policy_rules WHERE policy_id = ? AND rule_key = ? AND id != ?",
                (policy_id, rule["rule_key"], rule_id),
            ).fetchone()
            if duplicate:
                raise PolicyConflictError(f"规则键 {rule['rule_key']} 已存在")
            conn.execute(
                """
                UPDATE policy_rules SET rule_key = ?, type = ?, scope_json = ?, condition_json = ?,
                    effect = ?, message_template = ?, clause_ref = ?, priority = ?, enabled = ?
                WHERE id = ?
                """,
                (
                    rule["rule_key"], rule["type"], json.dumps(rule["scope"], ensure_ascii=False),
                    json.dumps(rule["condition"], ensure_ascii=False), rule["effect"],
                    rule["message_template"], rule["clause_ref"], rule["priority"],
                    1 if rule["enabled"] else 0, rule_id,
                ),
            )
        return self.get_rule(rule_id)

    def delete_rule(self, policy_id: str, rule_id: str) -> None:
        policy = self.get_policy(policy_id)
        if policy["status"] == "archived":
            raise PolicyConflictError("已归档政策不可删除规则")
        existing = self.get_rule(rule_id)
        if existing["policy_id"] != policy_id:
            raise KeyError(rule_id)
        with self._lock, self.connect() as conn:
            conn.execute("DELETE FROM policy_rules WHERE id = ?", (rule_id,))

    def record_evaluation(self, document_id: str, result: dict[str, Any]) -> None:
        clauses = [
            {
                "rule_id": item.get("rule_id"),
                "rule_key": item.get("rule_key"),
                "clause_ref": item.get("clause_ref"),
                "effect": item.get("effect"),
                "detail": item.get("detail"),
            }
            for item in result.get("matched_rules") or []
        ]
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO policy_evaluations (
                    id, document_id, policy_id, policy_version, created_at, status, clauses_json, result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex,
                    document_id,
                    result.get("policy_id"),
                    result.get("policy_version"),
                    now_iso(),
                    result.get("status", "unchecked"),
                    json.dumps(clauses, ensure_ascii=False),
                    json.dumps(result, ensure_ascii=False),
                ),
            )

    def list_evaluations(self, document_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM policy_evaluations WHERE document_id = ? ORDER BY created_at, rowid",
                (document_id,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "document_id": row["document_id"],
                "policy_id": row["policy_id"],
                "policy_version": row["policy_version"],
                "created_at": row["created_at"],
                "status": row["status"],
                "clauses": json.loads(row["clauses_json"] or "[]"),
                "result": json.loads(row["result_json"] or "{}"),
            }
            for row in rows
        ]

    def _policy_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        with self.connect() as conn:
            rule_rows = conn.execute(
                "SELECT * FROM policy_rules WHERE policy_id = ? ORDER BY priority DESC, rule_key", (row["id"],)
            ).fetchall()
        return {
            "id": row["id"],
            "name": row["name"],
            "version": row["version"],
            "status": row["status"],
            "effective_from": row["effective_from"],
            "effective_to": row["effective_to"],
            "source_doc": row["source_doc"],
            "notes": row["notes"],
            "created_at": row["created_at"],
            "rules": [self._rule_from_row(rule) for rule in rule_rows],
        }

    def _rule_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "policy_id": row["policy_id"],
            "rule_key": row["rule_key"],
            "type": row["type"],
            "scope": json.loads(row["scope_json"] or "{}"),
            "condition": json.loads(row["condition_json"] or "{}"),
            "effect": row["effect"],
            "message_template": row["message_template"],
            "clause_ref": row["clause_ref"],
            "priority": row["priority"],
            "enabled": bool(row["enabled"]),
        }
