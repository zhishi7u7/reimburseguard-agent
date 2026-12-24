from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .policy import approve_policy_exception, normalize_reimbursement_info, normalize_reimbursement_mode
from .schemas import normalize_fields


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Storage:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    file_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    ocr_text TEXT NOT NULL,
                    fields_json TEXT NOT NULL,
                    validation_json TEXT NOT NULL,
                    duplicate_of TEXT
                );
                CREATE TABLE IF NOT EXISTS transactions (
                    id TEXT PRIMARY KEY,
                    merchant TEXT NOT NULL,
                    transaction_date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    cardholder TEXT NOT NULL,
                    memo TEXT NOT NULL,
                    status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS policy_results (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS expense_records (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS automation_runs (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    log TEXT NOT NULL,
                    screenshot_path TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    model TEXT NOT NULL,
                    thinking TEXT NOT NULL,
                    reasoning_effort TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    observations_json TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    next_actions_json TEXT NOT NULL,
                    human_confirmation_required INTEGER NOT NULL,
                    public_rationale TEXT NOT NULL,
                    error TEXT NOT NULL,
                    confirmed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS agent_run_steps (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    output_json TEXT NOT NULL,
                    error TEXT NOT NULL,
                    requires_confirmation INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_tasks (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    total INTEGER NOT NULL DEFAULT 0,
                    completed INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_items (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    idx INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    document_id TEXT,
                    message TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS notifications (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'system',
                    level TEXT NOT NULL DEFAULT 'info',
                    title TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT '',
                    document_id TEXT,
                    task_id TEXT,
                    link TEXT NOT NULL DEFAULT '',
                    read INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS review_actions (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    assignee TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS appeals (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    reason TEXT NOT NULL,
                    requested_by TEXT NOT NULL DEFAULT '',
                    resolved_by TEXT NOT NULL DEFAULT '',
                    resolution TEXT NOT NULL DEFAULT '',
                    resolved_at TEXT NOT NULL DEFAULT ''
                );
                """
            )
            self._ensure_document_columns(conn)

    def _ensure_document_columns(self, conn: sqlite3.Connection) -> None:
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(documents)").fetchall()}
        columns = {
            "extraction_source": "TEXT NOT NULL DEFAULT 'rules'",
            "field_confidence_json": "TEXT NOT NULL DEFAULT '{}'",
            "field_sources_json": "TEXT NOT NULL DEFAULT '{}'",
            "low_confidence_json": "TEXT NOT NULL DEFAULT '[]'",
            "matched_transaction_id": "TEXT",
            "match_result_json": "TEXT NOT NULL DEFAULT '{}'",
            "policy_status": "TEXT NOT NULL DEFAULT 'unchecked'",
            "policy_result_json": "TEXT NOT NULL DEFAULT '{}'",
            "processing_stage": "TEXT NOT NULL DEFAULT 'extracted'",
            "source_channel": "TEXT NOT NULL DEFAULT 'upload'",
            "system_notices_json": "TEXT NOT NULL DEFAULT '[]'",
            "reimbursement_mode": "TEXT NOT NULL DEFAULT 'unset'",
            "reimbursement_mode_source": "TEXT NOT NULL DEFAULT 'auto'",
            "reimbursement_info_json": "TEXT NOT NULL DEFAULT '{}'",
            "ai_fields_snapshot_json": "TEXT NOT NULL DEFAULT '{}'",
            "human_edits_json": "TEXT NOT NULL DEFAULT '[]'",
            "risk_result_json": "TEXT NOT NULL DEFAULT '{}'",
            "risk_score": "INTEGER NOT NULL DEFAULT 0",
            "policy_evaluation_id": "TEXT",
            "employee_id": "TEXT NOT NULL DEFAULT ''",
            "employee_grade": "TEXT NOT NULL DEFAULT ''",
            "city_tier": "INTEGER",
            "evaluation_date": "TEXT",
            "duplicate_waived": "INTEGER NOT NULL DEFAULT 0",
            "nights": "REAL",
            "days": "REAL",
            "person_count": "INTEGER",
            "total_reimbursement_amount": "REAL",
            "department": "TEXT NOT NULL DEFAULT ''",
            "cost_center": "TEXT NOT NULL DEFAULT ''",
            "project_code": "TEXT NOT NULL DEFAULT ''",
            "assigned_to": "TEXT NOT NULL DEFAULT ''",
            "review_status": "TEXT NOT NULL DEFAULT 'open'",
            "verification_json": "TEXT NOT NULL DEFAULT '{}'",
        }
        for name, definition in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE documents ADD COLUMN {name} {definition}")

    def create_document(
        self,
        *,
        filename: str,
        stored_path: Path,
        file_sha256: str,
        ocr_text: str,
        fields: dict[str, Any],
        validation: dict[str, Any],
        duplicate_of: str | None = None,
        extraction_source: str = "rules",
        field_confidence: dict[str, float] | None = None,
        field_sources: dict[str, str] | None = None,
        low_confidence_fields: list[str] | None = None,
        processing_stage: str = "extracted",
        source_channel: str = "upload",
        system_notices: list[dict[str, Any]] | None = None,
        status: str | None = None,
        employee_id: str = "",
        employee_grade: str = "",
        city_tier: int | None = None,
        evaluation_date: str | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        document_id = document_id or uuid.uuid4().hex
        computed_status = status or ("needs_review" if not validation.get("valid") else "ready")
        if duplicate_of and status is None:
            computed_status = "duplicate"
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, stored_path, file_sha256, created_at, status,
                    ocr_text, fields_json, validation_json, duplicate_of,
                    extraction_source, field_confidence_json, field_sources_json,
                    low_confidence_json, policy_status, policy_result_json,
                    processing_stage, source_channel, match_result_json,
                    system_notices_json, reimbursement_mode, reimbursement_mode_source,
                    reimbursement_info_json, employee_id, employee_grade, city_tier, evaluation_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    filename,
                    str(stored_path),
                    file_sha256,
                    now_iso(),
                    computed_status,
                    ocr_text,
                    json.dumps(normalize_fields(fields), ensure_ascii=False),
                    json.dumps(validation, ensure_ascii=False),
                    duplicate_of,
                    extraction_source,
                    json.dumps(field_confidence or {}, ensure_ascii=False),
                    json.dumps(field_sources or {}, ensure_ascii=False),
                    json.dumps(low_confidence_fields or [], ensure_ascii=False),
                    "unchecked",
                    json.dumps({}, ensure_ascii=False),
                    processing_stage,
                    source_channel,
                    json.dumps({}, ensure_ascii=False),
                    json.dumps(system_notices or [], ensure_ascii=False),
                    "unset",
                    "auto",
                    json.dumps({}, ensure_ascii=False),
                    str(employee_id or ""),
                    str(employee_grade or ""),
                    city_tier,
                    evaluation_date,
                ),
            )
        self.record_audit_event(
            document_id,
            "document_uploaded",
            "票据已进入智能处理队列",
            {"filename": filename, "source_channel": source_channel},
        )
        return self.get_document(document_id)

    def complete_document_read(
        self,
        document_id: str,
        *,
        ocr_text: str,
        fields: dict[str, Any],
        validation: dict[str, Any],
        duplicate_of: str | None,
        extraction_source: str,
        field_confidence: dict[str, float],
        field_sources: dict[str, str],
        low_confidence_fields: list[str],
        processing_stage: str,
        system_notices: list[dict[str, Any]],
        ai_fields_snapshot: dict[str, Any] | None = None,
        risk_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        status = "needs_review" if not validation.get("valid") else "ready"
        if duplicate_of:
            status = "duplicate"
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = ?, ocr_text = ?, fields_json = ?, validation_json = ?,
                    duplicate_of = ?, extraction_source = ?, field_confidence_json = ?,
                    field_sources_json = ?, low_confidence_json = ?, policy_status = ?,
                    policy_result_json = ?, processing_stage = ?, match_result_json = ?,
                    matched_transaction_id = NULL, system_notices_json = ?,
                    ai_fields_snapshot_json = ?, human_edits_json = '[]',
                    risk_result_json = ?, risk_score = ?, duplicate_waived = 0
                WHERE id = ?
                """,
                (
                    status,
                    ocr_text,
                    json.dumps(normalize_fields(fields), ensure_ascii=False),
                    json.dumps(validation, ensure_ascii=False),
                    duplicate_of,
                    extraction_source,
                    json.dumps(field_confidence, ensure_ascii=False),
                    json.dumps(field_sources, ensure_ascii=False),
                    json.dumps(low_confidence_fields, ensure_ascii=False),
                    "unchecked",
                    json.dumps({}, ensure_ascii=False),
                    processing_stage,
                    json.dumps({}, ensure_ascii=False),
                    json.dumps(system_notices, ensure_ascii=False),
                    json.dumps(normalize_fields(ai_fields_snapshot or fields), ensure_ascii=False),
                    json.dumps(risk_result or {}, ensure_ascii=False),
                    int((risk_result or {}).get("risk_score") or 0),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "extraction_completed",
            "OCR/LLM 字段抽取完成",
            {
                "extraction_source": extraction_source,
                "low_confidence_fields": low_confidence_fields,
                "duplicate_of": duplicate_of,
            },
        )
        return self.get_document(document_id)

    def get_document(self, document_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if not row:
            raise KeyError(document_id)
        return self._document_from_row(row)

    def list_documents(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [self._document_from_row(row) for row in rows]

    def list_duplicate_candidates(self) -> list[dict[str, Any]]:
        return [
            {
                "id": document["id"],
                "invoice_number": document["fields"].get("invoice_number"),
                "file_sha256": document["file_sha256"],
            }
            for document in self.list_documents()
        ]

    def update_document_fields(
        self,
        document_id: str,
        fields: dict[str, Any],
        validation: dict[str, Any],
        *,
        field_confidence: dict[str, float] | None = None,
        field_sources: dict[str, str] | None = None,
        low_confidence_fields: list[str] | None = None,
        processing_stage: str | None = None,
        human_edits: list[dict[str, Any]] | None = None,
        risk_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        status = "ready" if validation.get("valid") else "needs_review"
        current = self.get_document(document_id)
        new_stage = processing_stage or current.get("processing_stage", "extracted")
        new_confidence = (
            field_confidence if field_confidence is not None else current.get("field_confidence", {})
        )
        new_sources = field_sources if field_sources is not None else current.get("field_sources", {})
        new_low = (
            low_confidence_fields
            if low_confidence_fields is not None
            else current.get("low_confidence_fields", [])
        )
        new_edits = human_edits if human_edits is not None else current.get("human_edits", [])
        new_risk = risk_result if risk_result is not None else {}
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET fields_json = ?, validation_json = ?, status = ?,
                    field_confidence_json = ?, field_sources_json = ?,
                    low_confidence_json = ?, processing_stage = ?,
                    policy_status = ?, policy_result_json = ?,
                    human_edits_json = ?, duplicate_waived = 0,
                    risk_result_json = ?, risk_score = ?
                WHERE id = ?
                """,
                (
                    json.dumps(normalize_fields(fields), ensure_ascii=False),
                    json.dumps(validation, ensure_ascii=False),
                    status,
                    json.dumps(new_confidence, ensure_ascii=False),
                    json.dumps(new_sources, ensure_ascii=False),
                    json.dumps(new_low, ensure_ascii=False),
                    new_stage,
                    "unchecked",
                    json.dumps({}, ensure_ascii=False),
                    json.dumps(new_edits, ensure_ascii=False),
                    json.dumps(new_risk, ensure_ascii=False),
                    int(new_risk.get("risk_score") or 0),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "fields_updated",
            "人工修正字段并重新校验",
            {
                "valid": validation.get("valid"),
                "processing_stage": new_stage,
                "human_edits": new_edits,
                "high_risk_edits": [edit for edit in new_edits if edit.get("risk_level") == "high"],
            },
        )
        return self.get_document(document_id)

    def confirm_not_duplicate(self, document_id: str) -> dict[str, Any]:
        current = self.get_document(document_id)
        validation = dict(current.get("validation", {}))
        warnings = [
            warning
            for warning in validation.get("warnings", [])
            if "重复" not in str(warning)
        ]
        validation["warnings"] = warnings
        status = "ready" if validation.get("valid") else "needs_review"
        processing_stage = current.get("processing_stage") or "extracted"
        if processing_stage == "blocked":
            processing_stage = "extracted"
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET duplicate_of = NULL, validation_json = ?, status = ?, processing_stage = ?,
                    policy_status = ?, policy_result_json = ?,
                    duplicate_waived = 1, risk_result_json = '{}', risk_score = 0
                WHERE id = ?
                """,
                (
                    json.dumps(validation, ensure_ascii=False),
                    status,
                    processing_stage,
                    "unchecked",
                    json.dumps({}, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "duplicate_confirmed_false_positive",
            "人工确认该票据不是重复报销",
            {"previous_duplicate_of": current.get("duplicate_of")},
        )
        return self.get_document(document_id)

    def escalate_policy_review(self, document_id: str) -> dict[str, Any]:
        current = self.get_document(document_id)
        policy_result = dict(current.get("policy_result") or {})
        explanations = list(policy_result.get("explanations") or [])
        if "转交审批" not in explanations:
            explanations.append("转交审批")
        policy_result["explanations"] = explanations
        policy_result.setdefault("warnings", [])
        policy_result.setdefault("blockers", [])
        if not policy_result.get("status") or policy_result.get("status") == "unchecked":
            policy_result["status"] = "warning"
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = ?, processing_stage = ?, policy_status = ?, policy_result_json = ?
                WHERE id = ?
                """,
                (
                    "needs_review",
                    "needs_human_review",
                    policy_result.get("status", "warning"),
                    json.dumps(policy_result, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "policy_escalated_for_review",
            "人工将政策风险转交审批",
            {"policy_status": policy_result.get("status", "warning")},
        )
        return self.get_document(document_id)

    def record_policy_exception(self, document_id: str, reason: str) -> dict[str, Any]:
        current = self.get_document(document_id)
        clean_reason = reason.strip() or "未填写例外原因"
        policy_result = approve_policy_exception(dict(current.get("policy_result") or {}), clean_reason)
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = ?, processing_stage = ?, policy_status = ?, policy_result_json = ?
                WHERE id = ?
                """,
                (
                    "needs_review",
                    "needs_human_review",
                    policy_result.get("status", "warning"),
                    json.dumps(policy_result, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "policy_exception_explained",
            "人工补充政策例外说明",
            {"reason": clean_reason},
        )
        return self.get_document(document_id)

    def abandon_review(self, document_id: str) -> dict[str, Any]:
        current = self.get_document(document_id)
        policy_result = dict(current.get("policy_result") or {})
        blockers = list(policy_result.get("blockers") or [])
        if "人工放弃处理" not in blockers:
            blockers.append("人工放弃处理")
        policy_result["blockers"] = blockers
        policy_result.setdefault("warnings", [])
        policy_result.setdefault("explanations", [])
        policy_result["status"] = "blocked"
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = ?, processing_stage = ?, policy_status = ?, policy_result_json = ?
                WHERE id = ?
                """,
                (
                    "abandoned",
                    "abandoned",
                    "blocked",
                    json.dumps(policy_result, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "review_abandoned",
            "人工放弃处理该票据",
            {"previous_status": current.get("status"), "previous_stage": current.get("processing_stage")},
        )
        return self.get_document(document_id)

    def mark_submitted(self, document_id: str) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                "UPDATE documents SET status = ?, processing_stage = ? WHERE id = ?",
                ("submitted", "submitted", document_id),
            )
        self.record_audit_event(
            document_id,
            "automation_submitted",
            "Agent 已完成浏览器自动填表提交",
            {},
        )

    def record_expense(self, payload: dict[str, Any]) -> dict[str, Any]:
        record_id = uuid.uuid4().hex
        clean_payload = normalize_fields(payload)
        clean_payload["document_id"] = payload.get("document_id", "")
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO expense_records (id, document_id, created_at, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    record_id,
                    clean_payload["document_id"],
                    now_iso(),
                    json.dumps(clean_payload, ensure_ascii=False),
                ),
            )
        return {"id": record_id, "created_at": now_iso(), **clean_payload}

    def list_expense_records(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM expense_records ORDER BY created_at DESC").fetchall()
        records: list[dict[str, Any]] = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            records.append({"id": row["id"], "created_at": row["created_at"], **payload})
        return records

    def record_automation_run(
        self, document_id: str, result: dict[str, Any], screenshot_path: Path
    ) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO automation_runs (
                    id, document_id, started_at, completed_at, success, log, screenshot_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex,
                    document_id,
                    result.get("started_at", now_iso()),
                    result.get("completed_at", now_iso()),
                    1 if result.get("success") else 0,
                    "\n".join(result.get("log", [])),
                    str(result.get("screenshot_path", screenshot_path) or ""),
                ),
            )

    def seed_demo_transactions(self) -> list[dict[str, Any]]:
        demo_transactions = [
            {
                "id": "TX20260628001",
                "merchant": "北京智联云服务有限公司",
                "transaction_date": "2026-06-28",
                "amount": 1180.0,
                "category": "办公/云服务",
                "cardholder": "林澈",
                "memo": "云服务资源包",
                "status": "unmatched",
            },
            {
                "id": "TX20260629003",
                "merchant": "城际出行服务有限公司",
                "transaction_date": "2026-06-29",
                "amount": 86.0,
                "category": "交通出行",
                "cardholder": "林澈",
                "memo": "客户拜访交通",
                "status": "unmatched",
            },
            {
                "id": "TX20260630008",
                "merchant": "南门里商务简餐",
                "transaction_date": "2026-06-30",
                "amount": 286.0,
                "category": "餐饮",
                "cardholder": "周岚",
                "memo": "商务午餐",
                "status": "unmatched",
            },
            {
                "id": "TX20260701002",
                "merchant": "杭城悦庭酒店管理有限公司",
                "transaction_date": "2026-07-01",
                "amount": 2388.0,
                "category": "差旅住宿",
                "cardholder": "周岚",
                "memo": "住宿结算",
                "status": "unmatched",
            },
            {
                "id": "tx-cloud-109",
                "merchant": "上海智造科技有限公司",
                "transaction_date": "2026-06-30",
                "amount": 109.0,
                "category": "办公/云服务",
                "cardholder": "陈晨",
                "memo": "云服务订阅",
                "status": "unmatched",
            },
            {
                "id": "tx-coffee-425",
                "merchant": "城南咖啡",
                "transaction_date": "2026-06-29",
                "amount": 42.5,
                "category": "餐饮",
                "cardholder": "陈晨",
                "memo": "客户沟通咖啡",
                "status": "unmatched",
            },
            {
                "id": "tx-hotel-3000",
                "merchant": "高端酒店",
                "transaction_date": "2026-06-30",
                "amount": 3000.0,
                "category": "差旅住宿",
                "cardholder": "陈晨",
                "memo": "超额住宿样例",
                "status": "unmatched",
            },
        ]
        with self._lock, self.connect() as conn:
            for tx in demo_transactions:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO transactions (
                        id, merchant, transaction_date, amount, category, cardholder, memo, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx["id"],
                        tx["merchant"],
                        tx["transaction_date"],
                        tx["amount"],
                        tx["category"],
                        tx["cardholder"],
                        tx["memo"],
                        tx["status"],
                    ),
                )
        return self.list_transactions()

    def list_transactions(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions ORDER BY transaction_date DESC, merchant"
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_transaction(self, transaction: dict[str, Any]) -> dict[str, Any]:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO transactions (
                    id, merchant, transaction_date, amount, category, cardholder, memo, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(transaction.get("id") or uuid.uuid4().hex),
                    str(transaction.get("merchant") or ""),
                    str(transaction.get("transaction_date") or ""),
                    float(transaction.get("amount") or 0.0),
                    str(transaction.get("category") or ""),
                    str(transaction.get("cardholder") or ""),
                    str(transaction.get("memo") or ""),
                    str(transaction.get("status") or "unmatched"),
                ),
            )
        return transaction

    def update_document_match(
        self, document_id: str, match_result: dict[str, Any]
    ) -> dict[str, Any]:
        matched_transaction_id = None
        if match_result.get("matched") and match_result.get("transaction"):
            matched_transaction_id = match_result["transaction"]["id"]
            with self.connect() as conn:
                conn.execute(
                    "UPDATE transactions SET status = ? WHERE id = ?",
                    ("matched", matched_transaction_id),
                )
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET matched_transaction_id = ?, match_result_json = ?
                WHERE id = ?
                """,
                (
                    matched_transaction_id,
                    json.dumps(match_result, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "transaction_matched",
            "执行企业卡交易匹配",
            match_result,
        )
        return self.get_document(document_id)

    def update_document_reimbursement(
        self,
        document_id: str,
        *,
        mode: str | None = None,
        mode_source: str | None = None,
        info: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        current = self.get_document(document_id)
        next_mode = current.get("reimbursement_mode", "unset")
        next_source = current.get("reimbursement_mode_source", "auto")
        next_info = normalize_reimbursement_info(current.get("reimbursement_info") or {})

        if mode is not None:
            next_mode = normalize_reimbursement_mode(mode)
        if mode_source is not None:
            source = str(mode_source or "").strip().lower()
            next_source = source if source in {"auto", "manual"} else next_source
        if info is not None:
            for key in ("reimburser_name", "payee_account", "payee_bank"):
                if key in info:
                    next_info[key] = str(info.get(key) or "").strip()
            next_info = normalize_reimbursement_info(next_info)

        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET reimbursement_mode = ?, reimbursement_mode_source = ?,
                    reimbursement_info_json = ?
                WHERE id = ?
                """,
                (
                    next_mode,
                    next_source,
                    json.dumps(next_info, ensure_ascii=False),
                    document_id,
                ),
            )
        self.record_audit_event(
            document_id,
            "reimbursement_mode_updated",
            "报销模式与收款信息已更新",
            {"mode": next_mode, "mode_source": next_source, "info_complete": all(next_info.values())},
        )
        return self.get_document(document_id)

    def update_document_context(self, document_id: str, context: dict[str, Any]) -> dict[str, Any]:
        """Persist employee/expense context used by policy scoping and risk."""

        current = self.get_document(document_id)
        fields: dict[str, Any] = {}
        if "employee_id" in context:
            fields["employee_id"] = str(context.get("employee_id") or "")
        if "employee_grade" in context or "grade" in context:
            fields["employee_grade"] = str(context.get("employee_grade", context.get("grade")) or "").strip().upper()
        if "city_tier" in context:
            raw = context.get("city_tier")
            try:
                fields["city_tier"] = int(raw) if raw not in (None, "") else None
            except (TypeError, ValueError):
                fields["city_tier"] = None
        if "evaluation_date" in context:
            raw_date = str(context.get("evaluation_date") or "").strip()
            fields["evaluation_date"] = raw_date or None
        for key in ("department", "cost_center", "project_code"):
            if key in context:
                fields[key] = str(context.get(key) or "").strip()
        for key, column in (
            ("nights", "nights"),
            ("days", "days"),
            ("person_count", "person_count"),
            ("total_reimbursement_amount", "total_reimbursement_amount"),
        ):
            if key in context:
                raw = context.get(key)
                try:
                    fields[column] = float(raw) if raw not in (None, "") else None
                except (TypeError, ValueError):
                    fields[column] = None
        if not fields:
            return current
        assignments = ", ".join(f"{column} = ?" for column in fields)
        with self._lock, self.connect() as conn:
            conn.execute(
                f"UPDATE documents SET {assignments} WHERE id = ?",
                (*fields.values(), document_id),
            )
        self.record_audit_event(
            document_id,
            "context_updated",
            "报销政策上下文已更新",
            {"context": fields},
        )
        return self.get_document(document_id)

    def update_document_policy(
        self,
        document_id: str,
        policy_result: dict[str, Any],
        processing_stage: str,
        *,
        policy_store: Any | None = None,
    ) -> dict[str, Any]:
        has_risk = bool(policy_result.get("risk_result"))
        duplicate_value = policy_result.get("duplicate_of") if "duplicate_of" in policy_result else None
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE documents
                SET policy_status = ?, policy_result_json = ?, processing_stage = ?,
                    status = CASE WHEN ? = 'blocked' THEN 'needs_review' ELSE status END,
                    risk_result_json = CASE WHEN ? = 1 THEN ? ELSE risk_result_json END,
                    risk_score = CASE WHEN ? = 1 THEN ? ELSE risk_score END,
                    duplicate_of = CASE WHEN ? = 1 THEN ? ELSE duplicate_of END
                WHERE id = ?
                """,
                (
                    policy_result.get("status", "unchecked"),
                    json.dumps(policy_result, ensure_ascii=False),
                    processing_stage,
                    policy_result.get("status"),
                    1 if has_risk else 0,
                    json.dumps(policy_result.get("risk_result") or {}, ensure_ascii=False),
                    1 if has_risk else 0,
                    int((policy_result.get("risk_result") or {}).get("risk_score") or policy_result.get("risk_score") or 0),
                    1 if "duplicate_of" in policy_result else 0,
                    duplicate_value,
                    document_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO policy_results (id, document_id, created_at, status, result_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex,
                    document_id,
                    now_iso(),
                    policy_result.get("status", "unchecked"),
                    json.dumps(policy_result, ensure_ascii=False),
                ),
            )
        self.record_audit_event(
            document_id,
            "policy_checked",
            "政策 Agent 已完成合规校验",
            {
                **policy_result,
                "policy_id": policy_result.get("policy_id"),
                "version": policy_result.get("policy_version") or policy_result.get("version"),
                "policy_version": policy_result.get("policy_version"),
                "clauses": [
                    item.get("clause_ref")
                    for item in policy_result.get("matched_rules") or []
                    if item.get("clause_ref")
                ],
                "clause_refs": [
                    item.get("clause_ref")
                    for item in policy_result.get("matched_rules") or []
                    if item.get("clause_ref")
                ],
            },
        )
        if policy_store is not None:
            policy_store.record_evaluation(document_id, policy_result)
        return self.get_document(document_id)

    def record_audit_event(
        self,
        document_id: str,
        event_type: str,
        title: str,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = {
            "id": uuid.uuid4().hex,
            "document_id": document_id,
            "created_at": now_iso(),
            "event_type": event_type,
            "title": title,
            "detail_json": json.dumps(detail or {}, ensure_ascii=False),
        }
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_events (id, document_id, created_at, event_type, title, detail_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event["id"],
                    event["document_id"],
                    event["created_at"],
                    event["event_type"],
                    event["title"],
                    event["detail_json"],
                ),
            )
        return {**event, "detail": detail or {}}

    def list_audit_events(self, document_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE document_id = ? ORDER BY created_at, rowid",
                (document_id,),
            ).fetchall()
        return [self._audit_from_row(row) for row in rows]

    def list_all_audit_events(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY created_at, rowid").fetchall()
        return [self._audit_from_row(row) for row in rows]

    def list_automation_runs(self, document_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM automation_runs WHERE document_id = ? ORDER BY started_at DESC",
                (document_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_agent_run(
        self,
        document_id: str,
        plan: dict[str, Any],
        *,
        model: str,
        thinking: str,
        reasoning_effort: str,
        status: str = "running",
        error: str = "",
    ) -> dict[str, Any]:
        run_id = uuid.uuid4().hex
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_runs (
                    id, document_id, created_at, completed_at, model, thinking,
                    reasoning_effort, status, source, goal, observations_json,
                    risk_level, next_actions_json, human_confirmation_required,
                    public_rationale, error, confirmed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    document_id,
                    now_iso(),
                    None,
                    model,
                    thinking,
                    reasoning_effort,
                    status,
                    plan.get("source", "rules"),
                    plan.get("goal", ""),
                    json.dumps(plan.get("observations", []), ensure_ascii=False),
                    plan.get("risk_level", "medium"),
                    json.dumps(plan.get("next_actions", []), ensure_ascii=False),
                    1 if plan.get("human_confirmation_required") else 0,
                    plan.get("public_rationale", ""),
                    error,
                    None,
                ),
            )
        self.record_audit_event(
            document_id,
            "agent_planned",
            "DeepSeek Agent 已生成受控行动计划",
            {"run_id": run_id, "status": status, "plan": plan},
        )
        return self.get_agent_run(run_id)

    def update_agent_run_status(
        self,
        run_id: str,
        status: str,
        *,
        error: str = "",
        confirmed: bool = False,
    ) -> dict[str, Any]:
        completed_at = now_iso() if status not in {"running", "waiting_confirmation"} else None
        confirmed_at = now_iso() if confirmed else None
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE agent_runs
                SET status = ?, completed_at = COALESCE(?, completed_at),
                    error = ?, confirmed_at = COALESCE(?, confirmed_at)
                WHERE id = ?
                """,
                (status, completed_at, error, confirmed_at, run_id),
            )
        return self.get_agent_run(run_id)

    def update_agent_run_plan(self, run_id: str, plan: dict[str, Any]) -> dict[str, Any]:
        """回填闭环执行完成后的计划摘要（goal/observations/risk_level/next_actions/public_rationale/source）。

        用于 DeepSeek 观察-思考-行动闭环：创建 agent_run 时计划尚未产生（要先跑完
        多轮工具调用才知道最终结论），闭环结束后再用本方法把结果写回同一行，
        不需要新增表结构。
        """

        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE agent_runs
                SET source = ?, goal = ?, observations_json = ?, risk_level = ?,
                    next_actions_json = ?, human_confirmation_required = ?, public_rationale = ?
                WHERE id = ?
                """,
                (
                    plan.get("source", "rules"),
                    plan.get("goal", ""),
                    json.dumps(plan.get("observations", []), ensure_ascii=False),
                    plan.get("risk_level", "medium"),
                    json.dumps(plan.get("next_actions", []), ensure_ascii=False),
                    1 if plan.get("human_confirmation_required") else 0,
                    plan.get("public_rationale", ""),
                    run_id,
                ),
            )
        return self.get_agent_run(run_id)

    def record_agent_run_step(
        self,
        run_id: str,
        document_id: str,
        tool_name: str,
        status: str,
        *,
        input_payload: dict[str, Any] | None = None,
        output_payload: dict[str, Any] | None = None,
        error: str = "",
        requires_confirmation: bool = False,
    ) -> dict[str, Any]:
        step_id = uuid.uuid4().hex
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_run_steps (
                    id, run_id, document_id, created_at, tool_name, status,
                    input_json, output_json, error, requires_confirmation
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    step_id,
                    run_id,
                    document_id,
                    now_iso(),
                    tool_name,
                    status,
                    json.dumps(input_payload or {}, ensure_ascii=False),
                    json.dumps(output_payload or {}, ensure_ascii=False),
                    error,
                    1 if requires_confirmation else 0,
                ),
            )
        event_type = "agent_tool_pending" if status == "pending_confirmation" else "agent_tool_executed"
        self.record_audit_event(
            document_id,
            event_type,
            f"Agent 工具 {tool_name} 状态：{status}",
            {"run_id": run_id, "step_id": step_id, "output": output_payload or {}, "error": error},
        )
        return self.get_agent_step(step_id)

    def update_pending_agent_step(
        self,
        run_id: str,
        tool_name: str,
        status: str,
        *,
        output_payload: dict[str, Any] | None = None,
        error: str = "",
    ) -> None:
        with self._lock, self.connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM agent_run_steps
                WHERE run_id = ? AND tool_name = ? AND status = 'pending_confirmation'
                ORDER BY created_at DESC, rowid DESC LIMIT 1
                """,
                (run_id, tool_name),
            ).fetchone()
            if not row:
                return
            conn.execute(
                """
                UPDATE agent_run_steps
                SET status = ?, output_json = ?, error = ?
                WHERE id = ?
                """,
                (
                    status,
                    json.dumps(output_payload or {}, ensure_ascii=False),
                    error,
                    row["id"],
                ),
            )

    def get_agent_run(self, run_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise KeyError(run_id)
        return self._agent_run_from_row(row)

    def get_agent_step(self, step_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM agent_run_steps WHERE id = ?", (step_id,)).fetchone()
        if not row:
            raise KeyError(step_id)
        return self._agent_step_from_row(row)

    def list_agent_runs(self, document_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_runs WHERE document_id = ? ORDER BY created_at DESC, rowid DESC",
                (document_id,),
            ).fetchall()
        return [self._agent_run_from_row(row) for row in rows]

    def document_ids_with_agent_runs(self) -> set[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT DISTINCT document_id FROM agent_runs").fetchall()
        return {str(row["document_id"]) for row in rows}

    def list_agent_run_steps(self, run_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_run_steps WHERE run_id = ? ORDER BY created_at, rowid",
                (run_id,),
            ).fetchall()
        return [self._agent_step_from_row(row) for row in rows]

    def update_document_verification(self, document_id: str, result: dict[str, Any]) -> dict[str, Any]:
        self.get_document(document_id)
        with self._lock, self.connect() as conn:
            conn.execute(
                "UPDATE documents SET verification_json = ? WHERE id = ?",
                (json.dumps(result, ensure_ascii=False), document_id),
            )
        return self.get_document(document_id)

    def update_document_review_state(
        self,
        document_id: str,
        *,
        assigned_to: str | None = None,
        review_status: str | None = None,
    ) -> dict[str, Any]:
        self.get_document(document_id)
        fields: dict[str, Any] = {}
        if assigned_to is not None:
            fields["assigned_to"] = assigned_to.strip()
        if review_status is not None:
            fields["review_status"] = review_status.strip() or "open"
        if fields:
            assignments = ", ".join(f"{column} = ?" for column in fields)
            with self._lock, self.connect() as conn:
                conn.execute(
                    f"UPDATE documents SET {assignments} WHERE id = ?",
                    (*fields.values(), document_id),
                )
        return self.get_document(document_id)

    # ---------- background task center ----------

    def create_task(
        self,
        task_type: str,
        items: list[dict[str, Any]],
        *,
        payload: dict[str, Any] | None = None,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        task_id = task_id or uuid.uuid4().hex
        created = now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO background_tasks
                (id, type, status, payload_json, total, completed, failed, result_json, error, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, 0, '{}', '', ?, ?)
                """,
                (
                    task_id,
                    task_type,
                    "queued",
                    json.dumps(payload or {}, ensure_ascii=False),
                    len(items),
                    created,
                    created,
                ),
            )
            for index, item in enumerate(items):
                conn.execute(
                    """
                    INSERT INTO task_items (id, task_id, idx, name, status, document_id, message, updated_at)
                    VALUES (?, ?, ?, ?, 'pending', ?, '', ?)
                    """,
                    (
                        f"{task_id}-{index}",
                        task_id,
                        index,
                        str(item.get("name") or item.get("filename") or f"item-{index + 1}"),
                        item.get("document_id"),
                        created,
                    ),
                )
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM background_tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                raise KeyError(task_id)
            items = conn.execute(
                "SELECT * FROM task_items WHERE task_id = ? ORDER BY idx",
                (task_id,),
            ).fetchall()
        return self._task_from_row(row, items)

    def list_tasks(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM background_tasks ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        tasks: list[dict[str, Any]] = []
        for row in rows:
            with self.connect() as conn:
                items = conn.execute(
                    "SELECT * FROM task_items WHERE task_id = ? ORDER BY idx",
                    (row["id"],),
                ).fetchall()
            tasks.append(self._task_from_row(row, items))
        return tasks

    def update_task(self, task_id: str, **changes: Any) -> dict[str, Any]:
        allowed = {"status", "completed", "failed", "result", "error"}
        fields: dict[str, Any] = {}
        for key, value in changes.items():
            if key not in allowed:
                continue
            if key == "result":
                fields["result_json"] = json.dumps(value or {}, ensure_ascii=False)
            else:
                fields[key] = value
        if fields:
            fields["updated_at"] = now_iso()
            assignments = ", ".join(f"{column} = ?" for column in fields)
            with self._lock, self.connect() as conn:
                conn.execute(
                    f"UPDATE background_tasks SET {assignments} WHERE id = ?",
                    (*fields.values(), task_id),
                )
        return self.get_task(task_id)

    def update_task_item(
        self,
        task_id: str,
        item_id: str,
        *,
        status: str,
        document_id: str | None = None,
        message: str = "",
    ) -> dict[str, Any]:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE task_items
                SET status = ?, document_id = COALESCE(?, document_id), message = ?, updated_at = ?
                WHERE id = ? AND task_id = ?
                """,
                (status, document_id, message, now_iso(), item_id, task_id),
            )
        return self.get_task(task_id)

    def _task_from_row(self, row: sqlite3.Row, items: list[sqlite3.Row]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "type": row["type"],
            "status": row["status"],
            "payload": json.loads(row["payload_json"] or "{}"),
            "total": int(row["total"] or 0),
            "completed": int(row["completed"] or 0),
            "failed": int(row["failed"] or 0),
            "result": json.loads(row["result_json"] or "{}"),
            "error": row["error"] or "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "items": [
                {
                    "id": item["id"],
                    "task_id": item["task_id"],
                    "idx": int(item["idx"]),
                    "name": item["name"],
                    "status": item["status"],
                    "document_id": item["document_id"],
                    "message": item["message"] or "",
                    "updated_at": item["updated_at"],
                }
                for item in items
            ],
        }

    # ---------- notifications ----------

    def create_notification(
        self,
        *,
        kind: str,
        title: str,
        message: str = "",
        level: str = "info",
        document_id: str | None = None,
        task_id: str | None = None,
        link: str = "",
    ) -> dict[str, Any]:
        notification_id = uuid.uuid4().hex
        created = now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO notifications
                (id, created_at, kind, level, title, message, document_id, task_id, link, read)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (notification_id, created, kind, level, title, message, document_id, task_id, link),
            )
        return self._notification_from_row(
            self._get_notification_row(notification_id)
        )

    def _get_notification_row(self, notification_id: str) -> sqlite3.Row:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
        if not row:
            raise KeyError(notification_id)
        return row

    def list_notifications(self, *, limit: int = 30, unread_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM notifications"
        params: list[Any] = []
        if unread_only:
            query += " WHERE read = 0"
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._notification_from_row(row) for row in rows]

    def unread_notification_count(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS count FROM notifications WHERE read = 0").fetchone()
        return int(row["count"] or 0)

    def mark_notification_read(self, notification_id: str) -> dict[str, Any]:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("UPDATE notifications SET read = 1 WHERE id = ?", (notification_id,))
            if cursor.rowcount == 0:
                raise KeyError(notification_id)
        return self._notification_from_row(self._get_notification_row(notification_id))

    def mark_all_notifications_read(self) -> int:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("UPDATE notifications SET read = 1 WHERE read = 0")
        return cursor.rowcount or 0

    def _notification_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "kind": row["kind"],
            "level": row["level"],
            "title": row["title"],
            "message": row["message"] or "",
            "document_id": row["document_id"],
            "task_id": row["task_id"],
            "link": row["link"] or "",
            "read": bool(row["read"]),
        }

    # ---------- review workflow ----------

    def add_review_action(
        self,
        document_id: str,
        *,
        actor: str,
        role: str,
        action: str,
        note: str = "",
        assignee: str = "",
    ) -> dict[str, Any]:
        self.get_document(document_id)
        action_id = uuid.uuid4().hex
        created = now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO review_actions (id, document_id, created_at, actor, role, action, note, assignee)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (action_id, document_id, created, actor, role, action, note.strip(), assignee.strip()),
            )
        return {
            "id": action_id,
            "document_id": document_id,
            "created_at": created,
            "actor": actor,
            "role": role,
            "action": action,
            "note": note.strip(),
            "assignee": assignee.strip(),
        }

    def list_review_actions(self, document_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT * FROM review_actions"
        params: list[Any] = []
        if document_id:
            query += " WHERE document_id = ?"
            params.append(document_id)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": row["id"],
                "document_id": row["document_id"],
                "created_at": row["created_at"],
                "actor": row["actor"],
                "role": row["role"],
                "action": row["action"],
                "note": row["note"],
                "assignee": row["assignee"],
            }
            for row in rows
        ]

    # ---------- appeals ----------

    def create_appeal(self, document_id: str, *, reason: str, requested_by: str) -> dict[str, Any]:
        self.get_document(document_id)
        clean_reason = reason.strip() or "员工对风险/政策结论有异议，申请复核"
        appeal_id = uuid.uuid4().hex
        created = now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                INSERT INTO appeals
                (id, document_id, created_at, updated_at, status, reason, requested_by, resolved_by, resolution, resolved_at)
                VALUES (?, ?, ?, ?, 'pending', ?, ?, '', '', '')
                """,
                (appeal_id, document_id, created, created, clean_reason, requested_by),
            )
        self.update_document_review_state(document_id, review_status="appealing")
        self.record_audit_event(
            document_id,
            "appeal_submitted",
            "员工提交报销申诉",
            {"appeal_id": appeal_id, "reason": clean_reason, "requested_by": requested_by},
        )
        return self.get_appeal(appeal_id)

    def get_appeal(self, appeal_id: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM appeals WHERE id = ?", (appeal_id,)).fetchone()
        if not row:
            raise KeyError(appeal_id)
        return self._appeal_from_row(row)

    def list_appeals(self, document_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT * FROM appeals"
        params: list[Any] = []
        if document_id:
            query += " WHERE document_id = ?"
            params.append(document_id)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._appeal_from_row(row) for row in rows]

    def resolve_appeal(self, appeal_id: str, *, status: str, resolution: str, resolved_by: str) -> dict[str, Any]:
        if status not in {"approved", "rejected"}:
            raise ValueError("status 必须为 approved 或 rejected")
        appeal = self.get_appeal(appeal_id)
        if appeal["status"] != "pending":
            raise ValueError("该申诉已处理")
        now = now_iso()
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                UPDATE appeals SET status = ?, resolution = ?, resolved_by = ?, resolved_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, resolution.strip(), resolved_by, now, now, appeal_id),
            )
        doc_state = "resolved" if status == "approved" else "rejected"
        self.update_document_review_state(appeal["document_id"], review_status=doc_state)
        if status == "approved":
            self.record_policy_exception(appeal["document_id"], resolution.strip() or appeal["reason"])
        self.record_audit_event(
            appeal["document_id"],
            "appeal_resolved",
            "财务已处理员工申诉",
            {
                "appeal_id": appeal_id,
                "status": status,
                "resolution": resolution.strip(),
                "resolved_by": resolved_by,
            },
        )
        return self.get_appeal(appeal_id)

    def _appeal_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "document_id": row["document_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "status": row["status"],
            "reason": row["reason"],
            "requested_by": row["requested_by"] or "",
            "resolved_by": row["resolved_by"] or "",
            "resolution": row["resolution"] or "",
            "resolved_at": row["resolved_at"] or "",
        }

    def reset_demo_data(self) -> dict[str, int]:
        """清空一次演示产生的业务数据，保留可复用的交易池和政策规则。"""

        tables = [
            "appeals",
            "review_actions",
            "notifications",
            "task_items",
            "background_tasks",
            "agent_run_steps",
            "agent_runs",
            "automation_runs",
            "expense_records",
            "audit_events",
            "policy_results",
            "policy_evaluations",
            "documents",
        ]
        deleted: dict[str, int] = {}
        with self._lock, self.connect() as conn:
            for table in tables:
                cursor = conn.execute(f"DELETE FROM {table}")
                deleted[table] = cursor.rowcount if cursor.rowcount is not None else 0
            conn.execute("UPDATE transactions SET status = 'unmatched'")
        return deleted

    def _document_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "filename": row["filename"],
            "stored_path": row["stored_path"],
            "file_sha256": row["file_sha256"],
            "created_at": row["created_at"],
            "status": row["status"],
            "ocr_text": row["ocr_text"],
            "fields": json.loads(row["fields_json"]),
            "validation": json.loads(row["validation_json"]),
            "duplicate_of": row["duplicate_of"],
            "extraction_source": row["extraction_source"],
            "field_confidence": json.loads(row["field_confidence_json"] or "{}"),
            "field_sources": json.loads(row["field_sources_json"] or "{}"),
            "low_confidence_fields": json.loads(row["low_confidence_json"] or "[]"),
            "matched_transaction_id": row["matched_transaction_id"],
            "match_result": json.loads(row["match_result_json"] or "{}"),
            "policy_status": row["policy_status"],
            "policy_result": json.loads(row["policy_result_json"] or "{}"),
            "processing_stage": row["processing_stage"],
            "source_channel": row["source_channel"],
            "system_notices": json.loads(row["system_notices_json"] or "[]"),
            "reimbursement_mode": row["reimbursement_mode"],
            "reimbursement_mode_source": row["reimbursement_mode_source"],
            "reimbursement_info": normalize_reimbursement_info(json.loads(row["reimbursement_info_json"] or "{}")),
            "ai_fields_snapshot": json.loads(row["ai_fields_snapshot_json"] or "{}"),
            "human_edits": json.loads(row["human_edits_json"] or "[]"),
            "risk_result": json.loads(row["risk_result_json"] or "{}"),
            "risk_score": int(row["risk_score"] or 0),
            "policy_evaluation_id": row["policy_evaluation_id"],
            "employee_id": row["employee_id"] or "",
            "employee_grade": row["employee_grade"] or "",
            "city_tier": row["city_tier"],
            "evaluation_date": row["evaluation_date"],
            "duplicate_waived": bool(row["duplicate_waived"]),
            "nights": row["nights"],
            "days": row["days"],
            "person_count": row["person_count"],
            "total_reimbursement_amount": row["total_reimbursement_amount"],
            "department": row["department"] or "",
            "cost_center": row["cost_center"] or "",
            "project_code": row["project_code"] or "",
            "assigned_to": row["assigned_to"] or "",
            "review_status": row["review_status"] or "open",
            "verification": json.loads(row["verification_json"] or "{}"),
        }

    def _audit_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "document_id": row["document_id"],
            "created_at": row["created_at"],
            "event_type": row["event_type"],
            "title": row["title"],
            "detail": json.loads(row["detail_json"] or "{}"),
        }

    def _agent_run_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        run = {
            "id": row["id"],
            "document_id": row["document_id"],
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
            "model": row["model"],
            "thinking": row["thinking"],
            "reasoning_effort": row["reasoning_effort"],
            "status": row["status"],
            "source": row["source"],
            "goal": row["goal"],
            "observations": json.loads(row["observations_json"] or "[]"),
            "risk_level": row["risk_level"],
            "next_actions": json.loads(row["next_actions_json"] or "[]"),
            "human_confirmation_required": bool(row["human_confirmation_required"]),
            "public_rationale": row["public_rationale"],
            "error": row["error"],
            "confirmed_at": row["confirmed_at"],
        }
        run["steps"] = self.list_agent_run_steps(run["id"])
        return run

    def _agent_step_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "run_id": row["run_id"],
            "document_id": row["document_id"],
            "created_at": row["created_at"],
            "tool_name": row["tool_name"],
            "status": row["status"],
            "input": json.loads(row["input_json"] or "{}"),
            "output": json.loads(row["output_json"] or "{}"),
            "error": row["error"],
            "requires_confirmation": bool(row["requires_confirmation"]),
        }
