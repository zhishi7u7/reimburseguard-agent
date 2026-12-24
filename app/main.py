from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .agent import (
    ExpenseAgent,
    HIGH_IMPACT_TOOLS,
    build_rule_based_plan,
    summarize_tool_output,
    tool_display_name,
    validate_agent_action,
)
from .automation import submit_expense_with_browser
from .clock import business_today
from .config import Settings
from .dashboard import build_dashboard
from .finance import (
    convert_fields_for_policy,
    load_budgets,
    load_exchange_rates,
    load_suppliers,
    verify_invoice,
)
from .intelligence import build_field_intelligence, decide_processing_stage
from .llm import FieldExtractor, get_llm_usage
from .matching import score_transaction_match
from .messages import (
    build_system_notice,
    humanize_llm_error,
    normalize_system_notices,
    sanitize_technical_detail,
)
from .ocr import extract_text_from_file
from .policy import build_action_plan, evaluate_policy, normalize_reimbursement_mode, reimbursement_info_complete
from .policy_draft import build_policy_draft, diff_policies, replay_policy_change, suggest_next_version
from .policy_engine import (
    PolicyConflictError,
    PolicyStore,
    PolicyValidationError,
    evaluate_policy_rules,
)
from .policy_service import evaluate_document_policy
from .operations import (
    audit_events_to_csv,
    build_precheck,
    compute_dashboard_trends,
    documents_to_csv,
    documents_to_xlsx,
    filter_audit_events,
    filter_documents,
    trace_field_in_ocr,
)
from .risk import compute_human_edits, evaluate_risk, load_company_profile
from .schemas import merge_fields, normalize_fields
from .storage import Storage
from .task_center import NotificationCenter, TaskCenter
from .validation import detect_duplicate, validate_invoice_fields

BASE_DIR = Path(__file__).resolve().parent

DEMO_INBOX_MESSAGES = [
    (
        "mail_20260628_cloud_service.txt",
        """
企业电子账单凭证
凭证编号: EC-20260628-4819
发票代码: DZ202604281001
发票号码: ZY202606280018
开票日期: 2026年06月28日
销售方名称: 北京智联云服务有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 云服务资源包
金额 ￥1113.21
税额 ￥66.79
价税合计 ￥1180.00
支付方式: 企业卡
""",
    ),
    (
        "mail_20260629_ride_receipt.txt",
        """
电子出行收据
商户名称: 城际出行服务有限公司
消费日期: 2026年06月29日
报销人: 林澈
明细: 虹桥枢纽至静安商务中心
支付方式: 企业卡
合计: ￥86.00
""",
    ),
    (
        "mail_20260701_hotel_statement.txt",
        """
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
""",
    ),
]


def create_app(
    *,
    database_path: Path | None = None,
    upload_dir: Path | None = None,
    screenshot_dir: Path | None = None,
    run_automation: bool | None = None,
    app_base_url: str | None = None,
    llm_api_key: str | None = None,
) -> FastAPI:
    settings = Settings.from_env()
    if database_path is not None:
        settings.database_path = Path(database_path)
    if upload_dir is not None:
        settings.upload_dir = Path(upload_dir)
    if screenshot_dir is not None:
        settings.screenshot_dir = Path(screenshot_dir)
    if run_automation is not None:
        settings.run_automation = run_automation
    if app_base_url is not None:
        settings.app_base_url = app_base_url
    if llm_api_key is not None:
        settings.llm_api_key = llm_api_key

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
    storage = Storage(settings.database_path)
    policy_store = PolicyStore(settings.database_path)
    extractor = FieldExtractor(settings)
    expense_agent = ExpenseAgent(settings)
    notifications = NotificationCenter(storage, settings)
    task_center = TaskCenter(storage, notifications)
    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    spa_index = BASE_DIR / "static" / "spa" / "index.html"

    def process_document_content(
        filename: str,
        content: bytes,
        source_channel: str = "upload",
        *,
        employee_id: str = "",
        employee_grade: str = "",
        city_tier: int | None = None,
        evaluation_date: str | None = None,
    ) -> dict[str, Any]:
        if not content:
            raise HTTPException(status_code=400, detail="上传文件为空")
        file_hash = hashlib.sha256(content).hexdigest()
        safe_name = Path(filename or "receipt.bin").name
        stored_path = settings.upload_dir / f"{file_hash[:12]}_{safe_name}"
        stored_path.write_bytes(content)
        ocr_result = extract_text_from_file(stored_path)
        ocr_text = ocr_result["text"]
        system_notices = [
            build_system_notice(
                sanitize_technical_detail(warning),
                level="warning",
                source=ocr_result.get("engine", "ocr"),
            )
            for warning in (ocr_result.get("warnings") or [])
        ]

        document = storage.create_document(
            filename=safe_name,
            stored_path=stored_path,
            file_sha256=file_hash,
            ocr_text=ocr_text,
            fields={},
            validation={"valid": True, "errors": [], "warnings": []},
            duplicate_of=None,
            extraction_source="ocr_ready",
            field_confidence={},
            field_sources={},
            low_confidence_fields=[],
            processing_stage="uploaded",
            source_channel=source_channel,
            system_notices=system_notices,
            status="uploaded",
            employee_id=employee_id,
            employee_grade=employee_grade,
            city_tier=city_tier,
            evaluation_date=evaluation_date,
        )
        storage.record_audit_event(
            document["id"],
            "ocr_completed",
            "上传阶段 OCR 已完成",
            {
                "engine": ocr_result.get("engine", "ocr"),
                "text_length": len(ocr_text),
                "warning_count": len(ocr_result.get("warnings") or []),
            },
        )
        return storage.get_document(document["id"])

    def document_has_field_understanding(document: dict[str, Any]) -> bool:
        return document.get("extraction_source") not in {"pending", "ocr_ready"}

    def extract_document_content(document: dict[str, Any]) -> dict[str, Any]:
        stored_path = Path(document["stored_path"])
        if not stored_path.exists() or not stored_path.is_file():
            raise HTTPException(status_code=404, detail="Original file not found")

        used_existing_ocr = bool(document.get("ocr_text"))
        if used_existing_ocr:
            ocr_result = {"text": document.get("ocr_text", ""), "engine": "upload-ocr", "warnings": []}
        else:
            ocr_result = extract_text_from_file(stored_path)
        ocr_text = ocr_result["text"]
        extraction = extractor.extract(ocr_text)
        fields = extraction["fields"]
        system_notices = list(document.get("system_notices") or [])
        for warning in ocr_result.get("warnings") or []:
            system_notices.append(
                build_system_notice(
                    sanitize_technical_detail(warning),
                    level="warning",
                    source=ocr_result.get("engine", "ocr"),
                )
            )
        system_notices.extend(normalize_system_notices(extraction.get("system_notices") or []))
        business_notes = []
        for note in fields.get("notes") or []:
            if str(note).startswith("规则抽取"):
                system_notices.append(build_system_notice(str(note), level="info", source="extractor"))
            else:
                business_notes.append(note)
        fields["notes"] = business_notes
        validation = validate_invoice_fields(fields)
        intelligence = build_field_intelligence(
            fields,
            ocr_text=ocr_text,
            source=extraction.get("source", "rules"),
            llm_field_confidence=extraction.get("field_confidence"),
        )
        existing_documents = [
            candidate
            for candidate in storage.list_documents()
            if candidate["id"] != document["id"] and document_has_field_understanding(candidate)
        ]
        risk_result = evaluate_risk(
            fields,
            existing_documents,
            document_id=document["id"],
            file_sha256=document["file_sha256"],
            low_confidence_fields=intelligence["low_confidence_fields"],
            field_confidence=intelligence["field_confidence"],
            evaluation_date=document.get("evaluation_date") or business_today().isoformat(),
            policy=policy_store.get_active_policy(),
            company_profile=load_company_profile(),
            ignore_duplicates=bool(document.get("duplicate_waived")),
            employee_id=document.get("employee_id") or None,
        )
        duplicate_of = risk_result.get("duplicate_of")
        if duplicate_of:
            validation["warnings"].append(f"疑似重复票据，已存在记录 {duplicate_of}")
        initial_policy_state = "warning" if not validation.get("valid") or duplicate_of else "unchecked"
        processing_stage = decide_processing_stage(
            fields, intelligence, {"status": initial_policy_state}
        )
        updated = storage.complete_document_read(
            document["id"],
            ocr_text=ocr_text,
            fields=fields,
            validation=validation,
            duplicate_of=duplicate_of,
            extraction_source=intelligence["extraction_source"],
            field_confidence=intelligence["field_confidence"],
            field_sources=intelligence["field_sources"],
            low_confidence_fields=intelligence["low_confidence_fields"],
            processing_stage=processing_stage,
            system_notices=system_notices,
            ai_fields_snapshot=fields,
            risk_result=risk_result,
        )
        return {
            "document": updated,
            "already_read": False,
            "extraction_source": intelligence["extraction_source"],
            "valid": validation.get("valid", False),
            "low_confidence_fields": intelligence["low_confidence_fields"],
            "duplicate_of": duplicate_of,
            "used_existing_ocr": used_existing_ocr,
        }

    def ensure_document_read(document_id: str, *, force: bool = False) -> dict[str, Any]:
        document = storage.get_document(document_id)
        already_read = document_has_field_understanding(document)
        if already_read and not force:
            return {
                "document": document,
                "already_read": True,
                "extraction_source": document.get("extraction_source", "unknown"),
                "valid": document.get("validation", {}).get("valid", False),
                "low_confidence_fields": document.get("low_confidence_fields", []),
                "duplicate_of": document.get("duplicate_of"),
                "used_existing_ocr": True,
            }
        return extract_document_content(document)

    def run_policy_check_for_document(document_id: str) -> dict[str, Any]:
        document = storage.get_document(document_id)
        previous_policy = document.get("policy_result") or {}
        policy_result = evaluate_document_policy(storage, policy_store, document)
        if previous_policy.get("approved_exceptions"):
            from .policy import apply_approved_policy_exceptions

            policy_result = apply_approved_policy_exceptions(
                policy_result, previous_policy.get("approved_exceptions") or []
            )
        stage = decide_processing_stage(
            document["fields"],
            {
                "low_confidence_fields": document.get("low_confidence_fields", []),
                "field_confidence": document.get("field_confidence", {}),
            },
            policy_result,
        )
        if policy_result.get("risk_result") and policy_result["risk_result"].get("requires_review") and policy_result.get("status") != "blocked":
            stage = "needs_human_review"
        storage.update_document_policy(document_id, policy_result, stage, policy_store=policy_store)
        if policy_result.get("status") == "blocked":
            notifications.notify(
                kind="risk",
                level="error",
                title="票据被政策拦截",
                message="；".join(str(item) for item in policy_result.get("blockers") or [])[:300] or "命中政策拦截规则",
                document_id=document_id,
                link=f"/documents/{document_id}",
            )
        elif stage == "needs_human_review":
            notifications.notify(
                kind="review",
                level="warning",
                title="票据需要人工复核",
                message="；".join(str(item) for item in (policy_result.get("warnings") or policy_result.get("blockers") or []))[:300] or "存在低置信度或风险提示",
                document_id=document_id,
                link=f"/documents/{document_id}",
            )
        return policy_result

    def infer_reimbursement_mode_from_match(document_id: str, match_result: dict[str, Any]) -> dict[str, Any]:
        document = storage.get_document(document_id)
        if document.get("reimbursement_mode_source") != "auto":
            return document
        inferred_mode = "corporate" if match_result.get("matched") else "personal"
        return storage.update_document_reimbursement(document_id, mode=inferred_mode, mode_source="auto")

    def is_browser_unavailable_error(exc: Exception) -> bool:
        message = str(exc).lower()
        unavailable_markers = [
            "executable doesn't exist",
            "playwright install",
            "browser is not available",
            "could not find chromium",
            "failed to launch",
            "browser type.launch",
            "no such file or directory",
        ]
        return any(marker in message for marker in unavailable_markers)

    def record_simulated_submission(document_id: str, reason: str) -> dict[str, Any]:
        result = {
            "success": True,
            "log": [
                "模拟提交成功：当前环境无法打开真实浏览器，系统已按同一提交链路记录留痕。",
                reason,
            ],
            "screenshot_path": "",
        }
        storage.record_automation_run(document_id, result, Path(""))
        storage.mark_submitted(document_id)
        return result

    def perform_browser_submission(document_id: str) -> dict[str, Any]:
        document = storage.get_document(document_id)
        if not document["validation"].get("valid"):
            raise HTTPException(status_code=409, detail="票据仍有校验错误，请先修正")
        if document.get("policy_status") == "blocked":
            raise HTTPException(status_code=409, detail="政策拦截：该票据不可自动提交")
        if not document_ready_for_submit(document):
            raise HTTPException(status_code=409, detail="票据尚未满足当前报销模式的提交条件")
        if document.get("status") == "submitted":
            raise HTTPException(status_code=409, detail="票据已提交，禁止重复提交")
        screenshot_path = settings.screenshot_dir / f"{document_id}.png"
        payload = {
            "document_id": document_id,
            **document["fields"],
            "reimbursement_mode": document.get("reimbursement_mode", "unset"),
            "reimbursement_info": document.get("reimbursement_info") or {},
        }
        storage.record_audit_event(
            document_id,
            "automation_planned",
            "Agent 已生成浏览器执行计划",
            {"plan": build_action_plan(document)},
        )
        if not settings.run_automation:
            return record_simulated_submission(
                document_id,
                "未打开真实浏览器；当前 RUN_AUTOMATION=false，验收时可开启 RUN_AUTOMATION 执行 Playwright。",
            )

        try:
            result = submit_expense_with_browser(settings.app_base_url, payload, screenshot_path)
        except Exception as exc:
            if is_browser_unavailable_error(exc):
                storage.record_audit_event(
                    document_id,
                    "automation_browser_unavailable",
                    "浏览器环境不可用，已记录模拟提交留痕",
                    {"error": sanitize_technical_detail(str(exc))},
                )
                return record_simulated_submission(
                    document_id,
                    f"浏览器不可用：{sanitize_technical_detail(str(exc))}",
                )
            result = {
                "success": False,
                "log": [f"自动化提交失败: {exc}"],
                "screenshot_path": str(screenshot_path),
            }
            storage.record_automation_run(document_id, result, screenshot_path)
            raise HTTPException(status_code=500, detail=result["log"][0]) from exc
        storage.record_automation_run(document_id, result, screenshot_path)
        storage.mark_submitted(document_id)
        return result

    def actor_from_request(request: Request) -> tuple[str, str]:
        role = request.headers.get("x-actor-role", "admin").strip().lower() or "admin"
        if role not in {"employee", "reviewer", "admin"}:
            raise HTTPException(status_code=403, detail="无效的角色请求头 X-Actor-Role")
        default_names = {"employee": "员工", "reviewer": "财务复核", "admin": "财务管理员"}
        name = unquote(request.headers.get("x-actor-name", "")).strip() or default_names[role]
        return role, name

    def require_reviewer_role(request: Request, allowed: tuple[str, ...] = ("reviewer", "admin")) -> tuple[str, str]:
        role, actor = actor_from_request(request)
        if role not in allowed:
            raise HTTPException(status_code=403, detail="当前角色无权执行该操作")
        return role, actor

    def run_batch_upload_item(item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        task_id = str(item.get("task_id") or "")
        safe_name = Path(str(item.get("name") or "receipt.bin")).name
        staged = settings.upload_dir / "task_staging" / task_id / f"{item.get('idx', 0)}_{safe_name}"
        if not staged.exists():
            raise FileNotFoundError(f"暂存文件不存在：{safe_name}")
        city_tier = payload.get("city_tier")
        document = process_document_content(
            safe_name,
            staged.read_bytes(),
            "batch_upload",
            employee_id=str(payload.get("employee_id") or ""),
            employee_grade=str(payload.get("employee_grade") or ""),
            city_tier=int(city_tier) if str(city_tier or "").isdigit() else None,
            evaluation_date=str(payload.get("evaluation_date") or "") or None,
        )
        return {"document_id": document["id"], "message": f"OCR 完成：{safe_name}"}

    def run_batch_agent_item(item: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        document_id = str(item.get("document_id") or "")
        if not document_id:
            raise ValueError("缺少 document_id")
        final: dict[str, Any] | None = None
        for event in _run_agent_events(document_id, user_instruction=""):
            if event["type"] == "error":
                raise RuntimeError(str(event.get("detail") or "Agent 运行失败"))
            if event["type"] == "done":
                final = event
        status = str((final or {}).get("status") or "unknown")
        return {"document_id": document_id, "message": f"Agent 完成，状态：{status}"}

    def task_handler_for(task_type: str):
        if task_type == "batch_upload":
            return run_batch_upload_item
        if task_type == "batch_agent":
            return run_batch_agent_item
        raise HTTPException(status_code=400, detail=f"不支持的任务类型：{task_type}")

    def enriched_audit_events() -> list[dict[str, Any]]:
        filenames = {doc["id"]: doc.get("filename") or "" for doc in storage.list_documents()}
        events = []
        for event in reversed(storage.list_all_audit_events()):
            events.append({**event, "document_filename": filenames.get(str(event.get("document_id") or ""), "")})
        return events

    def normalize_agent_message(payload: Any) -> str:
        if not isinstance(payload, dict):
            return ""
        message = str(payload.get("message") or "").strip()
        return message[:1200]

    async def read_agent_message_from_request(request: Request) -> str:
        raw = await request.body()
        if not raw.strip():
            return ""
        try:
            payload = json.loads(raw)
        except ValueError:
            return ""
        return normalize_agent_message(payload)

    def build_agent_context(document_id: str, user_instruction: str = "") -> dict[str, Any]:
        document = storage.get_document(document_id)
        context = {
            "document": {
                **document,
                "ocr_text": document.get("ocr_text", "")[:4000],
            },
            "transactions": storage.list_transactions(),
            "audit_events": storage.list_audit_events(document_id)[-12:],
            "agent_constraints": {
                "max_tool_steps": 6,
                "high_impact_requires_confirmation": sorted(HIGH_IMPACT_TOOLS),
            },
        }
        if user_instruction:
            context["user_instruction"] = user_instruction
        return context

    def policy_allows_submit(document: dict[str, Any]) -> bool:
        policy_result = document.get("policy_result") or {}
        policy_status = document.get("policy_status")
        mode = normalize_reimbursement_mode(document.get("reimbursement_mode"))
        if policy_result.get("required_approvals"):
            return False
        risk_result = document.get("risk_result") or policy_result.get("risk_result") or {}
        if risk_result.get("requires_review") and policy_status == "blocked":
            return False
        if policy_status == "pass":
            return True
        if policy_status != "warning":
            return False
        if policy_result.get("blockers"):
            return False
        if not policy_result.get("approved_exceptions"):
            return False
        warning_text = "\n".join(str(item) for item in policy_result.get("warnings") or [])
        if "关键字段置信度偏低" in warning_text:
            return False
        if mode == "corporate" and "未匹配企业卡交易" in warning_text:
            return False
        return True

    def document_ready_for_submit(document: dict[str, Any]) -> bool:
        mode = normalize_reimbursement_mode(document.get("reimbursement_mode"))
        mode_gate = True
        if mode == "corporate":
            mode_gate = bool(document.get("matched_transaction_id"))
        elif mode == "personal":
            mode_gate = reimbursement_info_complete(document.get("reimbursement_info") or {})
        else:
            mode_gate = False
        return (
            bool(document.get("validation", {}).get("valid"))
            and policy_allows_submit(document)
            and mode_gate
            and not document.get("duplicate_of")
            and document.get("status") != "submitted"
        )

    def submit_confirmation_already_present(steps: list[dict[str, Any]]) -> bool:
        return any(step.get("tool_name") == "submit_expense_form" for step in steps) or any(
            step.get("status") == "pending_confirmation" for step in steps
        )

    def ensure_submit_confirmation_step(run_id: str, document_id: str, steps: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        if submit_confirmation_already_present(steps):
            return
        document = storage.get_document(document_id)
        if not document_ready_for_submit(document):
            return

        run_snapshot = storage.get_agent_run(run_id)
        next_actions = list(run_snapshot.get("next_actions") or [])
        if not any(action.get("tool_name") == "submit_expense_form" for action in next_actions):
            next_actions.append(
                {
                    "tool_name": "submit_expense_form",
                    "arguments": {"source": "backend_submit_safeguard"},
                    "reason": "票据已满足提交条件，后端补齐高影响动作确认步骤",
                    "requires_confirmation": True,
                }
            )
        observations = list(run_snapshot.get("observations") or [])
        observations.append("票据已满足提交条件，后端已补齐浏览器提交前的人工确认步骤。")
        storage.update_agent_run_plan(
            run_id,
            {
                "source": run_snapshot.get("source") or "deepseek-react-final",
                "goal": run_snapshot.get("goal") or "完成票据提交前确认",
                "observations": observations,
                "risk_level": run_snapshot.get("risk_level") or "medium",
                "next_actions": next_actions,
                "human_confirmation_required": True,
                "public_rationale": run_snapshot.get("public_rationale")
                or "票据校验通过、交易已匹配、政策未拦截，提交前需要人工确认。",
            },
        )
        storage.record_audit_event(
            document_id,
            "agent_submit_safeguard",
            "Agent 已补齐提交确认步骤",
            {"run_id": run_id},
        )
        tool_name = "submit_expense_form"
        yield {"type": "tool_call_started", "tool_name": tool_name, "display_name": tool_display_name(tool_name)}
        step = execute_agent_tool(
            document_id,
            run_id,
            {"tool_name": tool_name, "arguments": {"source": "backend_submit_safeguard"}},
        )
        yield {
            "type": "tool_call_finished",
            "tool_name": tool_name,
            "display_name": tool_display_name(tool_name),
            "status": step["status"],
            "error": step.get("error", ""),
            "summary": summarize_tool_output(tool_name, step.get("output") or {}),
        }
        if step["status"] == "pending_confirmation":
            yield {"type": "waiting_confirmation", "tool_name": tool_name}

    def execute_agent_tool(document_id: str, run_id: str, action: dict[str, Any]) -> dict[str, Any]:
        validation = validate_agent_action(action)
        if not validation.allowed:
            return storage.record_agent_run_step(
                run_id,
                document_id,
                validation.tool_name or "unknown",
                "blocked",
                input_payload=action,
                error=validation.error,
            )
        if validation.tool_name in HIGH_IMPACT_TOOLS and validation.requires_confirmation:
            return storage.record_agent_run_step(
                run_id,
                document_id,
                validation.tool_name,
                "pending_confirmation",
                input_payload=validation.arguments,
                output_payload={"message": "高影响动作等待人工确认"},
                requires_confirmation=True,
            )

        try:
            if validation.tool_name == "extract_fields":
                read_result = ensure_document_read(document_id, force=True)
                updated = read_result["document"]
                output = {
                    "extraction_source": updated["extraction_source"],
                    "valid": updated["validation"]["valid"],
                    "already_read": read_result["already_read"],
                    "low_confidence_fields": updated.get("low_confidence_fields", []),
                    "duplicate_of": updated.get("duplicate_of"),
                }
            elif validation.tool_name == "match_transaction":
                document = storage.get_document(document_id)
                result = score_transaction_match(document["fields"], storage.list_transactions())
                storage.update_document_match(document_id, result)
                infer_reimbursement_mode_from_match(document_id, result)
                output = result
            elif validation.tool_name == "policy_check":
                output = run_policy_check_for_document(document_id)
            elif validation.tool_name == "request_human_review":
                output = {"message": validation.arguments.get("reason") or validation.reason or "需要人工复核"}
                storage.record_audit_event(document_id, "human_review_requested", "Agent 已转人工复核", output)
            elif validation.tool_name == "prepare_browser_submission":
                document = storage.get_document(document_id)
                output = {"plan": build_action_plan(document), "fields_snapshot": document["fields"]}
                storage.record_audit_event(document_id, "submission_prepared", "Agent 已生成提交前字段快照", output)
            else:
                output = {"message": "工具未执行"}
            return storage.record_agent_run_step(
                run_id,
                document_id,
                validation.tool_name,
                "completed",
                input_payload=validation.arguments,
                output_payload=output,
            )
        except Exception as exc:
            return storage.record_agent_run_step(
                run_id,
                document_id,
                validation.tool_name,
                "failed",
                input_payload=validation.arguments,
                error=str(exc),
            )

    def execute_plan_actions_stream(
        run_id: str, document_id: str, actions: list[dict[str, Any]]
    ) -> Iterator[dict[str, Any]]:
        """按顺序机械执行一份已经产出的完整动作清单（规则兜底路径专用），边执行边 yield 进度事件。

        真正的 DeepSeek 闭环路径不走这里：它在 `ExpenseAgent.run_react_loop_stream` 里
        逐步调用 `execute_agent_tool` 并把结果回灌模型，而不是提前拿到整份清单。
        """

        for action in actions[:6]:
            tool_name = action.get("tool_name", "unknown")
            document = storage.get_document(document_id)
            if document.get("policy_status") == "blocked" and tool_name != "request_human_review":
                yield {"type": "tool_call_started", "tool_name": tool_name, "display_name": tool_display_name(tool_name)}
                storage.record_agent_run_step(
                    run_id,
                    document_id,
                    tool_name,
                    "blocked",
                    input_payload=action,
                    error="政策已拦截，后续工具停止执行",
                )
                yield {
                    "type": "tool_call_finished",
                    "tool_name": tool_name,
                    "display_name": tool_display_name(tool_name),
                    "status": "blocked",
                    "error": "政策已拦截，后续工具停止执行",
                    "summary": "政策已拦截，我已停止后续自动执行。",
                }
                break
            yield {"type": "tool_call_started", "tool_name": tool_name, "display_name": tool_display_name(tool_name)}
            step = execute_agent_tool(document_id, run_id, action)
            yield {
                "type": "tool_call_finished",
                "tool_name": tool_name,
                "display_name": tool_display_name(tool_name),
                "status": step["status"],
                "error": step.get("error", ""),
                "summary": summarize_tool_output(tool_name, step.get("output") or {}),
            }
            if step["status"] in {"failed", "blocked", "pending_confirmation"}:
                if step["status"] != "pending_confirmation":
                    break

    def execute_plan_actions(run_id: str, document_id: str, actions: list[dict[str, Any]]) -> None:
        """`execute_plan_actions_stream` 的同步薄封装：忽略进度事件，跑到底即可。"""

        for _ in execute_plan_actions_stream(run_id, document_id, actions):
            pass

    def resolve_agent_run_status(document_id: str, steps: list[dict[str, Any]]) -> str:
        document = storage.get_document(document_id)
        if any(step["status"] == "failed" for step in steps):
            return "failed"
        if any(step["status"] == "blocked" for step in steps) or document.get("policy_status") == "blocked":
            return "blocked"
        if any(step["tool_name"] == "request_human_review" for step in steps):
            return "needs_human_review"
        if any(step["status"] == "pending_confirmation" for step in steps):
            return "waiting_confirmation"
        return "completed"

    app = FastAPI(title="ReimburseGuard 智票风控 Agent", version="2.0.0")
    app.state.settings = settings
    app.state.storage = storage
    app.state.policy_store = policy_store
    app.state.notifications = notifications
    app.state.task_center = task_center
    app.router.add_event_handler("shutdown", task_center.shutdown)

    @app.middleware("http")
    async def disable_shell_cache(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/documents/") or path.startswith("/expense"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    app.mount("/screenshots", StaticFiles(directory=str(settings.screenshot_dir)), name="screenshots")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # ---------- task center / notifications / exports / search / operations ----------

    @app.post("/api/tasks/batch-upload", status_code=202)
    async def create_batch_upload_task(
        files: list[UploadFile] = File(...),
        employee_id: str = Form(""),
        employee_grade: str = Form(""),
        city_tier: str = Form(""),
        evaluation_date: str = Form(""),
    ) -> JSONResponse:
        if not files:
            raise HTTPException(status_code=400, detail="至少上传一个文件")
        task_id = uuid.uuid4().hex
        staging = settings.upload_dir / "task_staging" / task_id
        staging.mkdir(parents=True, exist_ok=True)
        items: list[dict[str, Any]] = []
        for index, file in enumerate(files):
            safe_name = Path(file.filename or f"receipt_{index + 1}.bin").name
            content = await file.read()
            if not content:
                continue
            (staging / f"{index}_{safe_name}").write_bytes(content)
            items.append({"name": safe_name})
        if not items:
            raise HTTPException(status_code=400, detail="上传文件均为空")
        payload = {
            "employee_id": employee_id,
            "employee_grade": employee_grade,
            "city_tier": city_tier,
            "evaluation_date": evaluation_date,
        }
        task = storage.create_task("batch_upload", items, payload=payload, task_id=task_id)
        task_center.submit(task_id, run_batch_upload_item)
        return JSONResponse(task, status_code=202)

    @app.post("/api/tasks/batch-agent", status_code=202)
    async def create_batch_agent_task(request: Request) -> JSONResponse:
        payload = await request.json()
        ids = payload.get("document_ids") if isinstance(payload, dict) else None
        if not isinstance(ids, list) or not ids:
            raise HTTPException(status_code=422, detail="document_ids 必须是非空数组")
        docs = []
        for document_id in ids:
            try:
                docs.append(storage.get_document(str(document_id)))
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=f"Document not found: {document_id}") from exc
        task_id = uuid.uuid4().hex
        items = [{"name": doc["filename"], "document_id": doc["id"]} for doc in docs]
        task = storage.create_task("batch_agent", items, payload={"document_ids": [doc["id"] for doc in docs]}, task_id=task_id)
        task_center.submit(task_id, run_batch_agent_item)
        return JSONResponse(task, status_code=202)

    @app.get("/api/tasks")
    def list_tasks(limit: int = 50) -> list[dict[str, Any]]:
        return storage.list_tasks(limit=max(1, min(limit, 100)))

    @app.get("/api/tasks/{task_id}")
    def get_task(task_id: str) -> dict[str, Any]:
        try:
            return storage.get_task(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc

    @app.post("/api/tasks/{task_id}/cancel")
    def cancel_task(task_id: str) -> dict[str, Any]:
        try:
            return task_center.cancel(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc

    @app.post("/api/tasks/{task_id}/retry")
    def retry_task(task_id: str) -> dict[str, Any]:
        try:
            task = storage.get_task(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc
        try:
            return task_center.retry(task_id, task_handler_for(str(task["type"])))
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/notifications")
    def list_notifications(limit: int = 30, unread_only: bool = False) -> dict[str, Any]:
        return {
            "items": storage.list_notifications(limit=max(1, min(limit, 100)), unread_only=unread_only),
            "unread_count": storage.unread_notification_count(),
        }

    @app.post("/api/notifications/read-all")
    def read_all_notifications() -> dict[str, Any]:
        updated = storage.mark_all_notifications_read()
        return {"updated": updated, "unread_count": storage.unread_notification_count()}

    @app.post("/api/notifications/{notification_id}/read")
    def read_notification(notification_id: str) -> dict[str, Any]:
        try:
            item = storage.mark_notification_read(notification_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Notification not found") from exc
        return {"item": item, "unread_count": storage.unread_notification_count()}

    @app.get("/api/exports/documents")
    def export_documents(
        format: str = "csv",
        q: str = "",
        status: str = "",
        policy_status: str = "",
        risk_level: str = "",
        employee_id: str = "",
        review_status: str = "",
        date_from: str = "",
        date_to: str = "",
    ) -> Response:
        docs = filter_documents(
            storage.list_documents(),
            q=q,
            status=status,
            policy_status=policy_status,
            risk_level=risk_level,
            employee_id=employee_id,
            review_status=review_status,
            date_from=date_from,
            date_to=date_to,
        )
        stamp = business_today().isoformat().replace("-", "")
        if format.lower() == "xlsx":
            return Response(
                content=documents_to_xlsx(docs),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="reimburseguard-documents-{stamp}.xlsx"'},
            )
        return Response(
            content=documents_to_csv(docs),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="reimburseguard-documents-{stamp}.csv"'},
        )

    @app.get("/api/exports/audit")
    def export_audit(
        q: str = "",
        event_type: str = "",
        document_id: str = "",
        date_from: str = "",
        date_to: str = "",
        actor: str = "",
    ) -> Response:
        events = filter_audit_events(
            enriched_audit_events(),
            q=q,
            event_type=event_type,
            document_id=document_id,
            date_from=date_from,
            date_to=date_to,
            actor=actor,
        )
        stamp = business_today().isoformat().replace("-", "")
        return Response(
            content=audit_events_to_csv(events),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="reimburseguard-audit-{stamp}.csv"'},
        )

    @app.get("/api/audit/events")
    def audit_events_search(
        q: str = "",
        event_type: str = "",
        document_id: str = "",
        date_from: str = "",
        date_to: str = "",
        actor: str = "",
        limit: int = 100,
    ) -> dict[str, Any]:
        events = filter_audit_events(
            enriched_audit_events(),
            q=q,
            event_type=event_type,
            document_id=document_id,
            date_from=date_from,
            date_to=date_to,
            actor=actor,
        )
        safe_limit = max(1, min(limit, 500))
        return {"total": len(events), "items": events[:safe_limit], "limit": safe_limit}

    @app.get("/api/dashboard/trends")
    def dashboard_trends(days: int = 14) -> dict[str, Any]:
        safe_days = max(1, min(days, 90))
        return {"days": safe_days, "items": compute_dashboard_trends(storage, days=safe_days)}

    @app.get("/api/llm/usage")
    def llm_usage() -> dict[str, Any]:
        usage = get_llm_usage()
        calls = int(usage.get("calls") or 0)
        return {
            "usage": usage,
            "avg_tokens_per_call": round(int(usage.get("total_tokens") or 0) / calls, 1) if calls else 0,
            "config": {
                "enabled": bool(settings.llm_api_key),
                "model": settings.llm_model,
                "thinking": settings.llm_thinking,
                "reasoning_effort": settings.llm_reasoning_effort,
                "max_tokens": settings.llm_max_tokens,
            },
            "prompt_version": "policy-draft-v1 / invoice-extract-v2",
            "scope": "当前进程启动以来累计（重启归零）",
        }

    @app.get("/api/finance/config")
    def finance_config() -> dict[str, Any]:
        exchange = load_exchange_rates()
        budgets = load_budgets()
        suppliers = load_suppliers()
        return {
            "exchange_rates": exchange,
            "budgets": budgets,
            "suppliers": {
                "blacklist_count": len(suppliers.get("blacklist") or []),
                "watchlist_count": len(suppliers.get("watchlist") or []),
                "whitelist_count": len(suppliers.get("whitelist") or []),
            },
            "invoice_verification_provider": os.getenv("INVOICE_VERIFY_PROVIDER", "mock") or "mock",
        }

    @app.post("/api/precheck")
    async def precheck(request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        fields = payload.get("fields")
        if not isinstance(fields, dict):
            fields = {key: value for key, value in payload.items() if key not in {"context", "employee_id", "employee_grade", "grade", "city_tier", "department", "cost_center", "project_code", "evaluation_date", "nights", "days", "person_count", "total_reimbursement_amount"}}
        context = dict(payload.get("context") or {})
        for key in ("employee_id", "employee_grade", "grade", "city_tier", "department", "cost_center", "project_code", "evaluation_date", "nights", "days", "person_count", "total_reimbursement_amount"):
            if key in payload and key not in context:
                context[key] = payload[key]
        return build_precheck(storage, policy_store, fields, context)

    @app.get("/api/review/templates")
    def review_templates() -> list[dict[str, str]]:
        return [
            {"id": "dup", "title": "疑似重复", "note": "请核对是否已在其他员工或其他月份报销，如已报销请撤回本次申请。"},
            {"id": "missing", "title": "材料缺件", "note": "请补充完整发票号码、消费明细或行程单后重新提交。"},
            {"id": "policy", "title": "超标准", "note": "本次支出超过公司费用标准，请补充业务必要说明或走专项审批。"},
            {"id": "amount", "title": "金额不一致", "note": "票面金额与报销申请金额不一致，请核对原始凭证后修改。"},
            {"id": "exception", "title": "例外通过", "note": "业务必要且已确认真实性，同意本次政策例外并留痕。"},
            {"id": "verified", "title": "复核通过", "note": "已核对原件与风险提示，同意进入提交确认流程。"},
        ]

    @app.get("/api/appeals")
    def list_all_appeals(status: str = "", limit: int = 100) -> list[dict[str, Any]]:
        items = storage.list_appeals(limit=max(1, min(limit, 300)))
        if status:
            items = [item for item in items if item.get("status") == status]
        return items

    def spa_shell() -> FileResponse:
        if not spa_index.exists():
            raise HTTPException(status_code=503, detail="SPA assets are not built. Run `npm run build` in frontend.")
        return FileResponse(spa_index)

    @app.get("/", response_class=HTMLResponse)
    def index() -> FileResponse:
        return spa_shell()

    @app.get("/documents/{document_id}", response_class=HTMLResponse)
    def document_review(document_id: str) -> FileResponse:
        return spa_shell()

    @app.post("/api/documents", status_code=201)
    def upload_document(
        file: UploadFile = File(...),
        employee_id: str = Form(""),
        employee_grade: str = Form(""),
        city_tier: str = Form(""),
        evaluation_date: str = Form(""),
    ) -> JSONResponse:
        document = process_document_content(
            file.filename or "receipt.bin",
            file.file.read(),
            employee_id=employee_id,
            employee_grade=employee_grade,
            city_tier=int(city_tier) if city_tier.strip().isdigit() else None,
            evaluation_date=evaluation_date.strip() or None,
        )
        return JSONResponse(document, status_code=201)

    @app.post("/api/documents/batch", status_code=201)
    def upload_documents_batch(
        files: list[UploadFile] = File(...),
        employee_id: str = Form(""),
        employee_grade: str = Form(""),
        city_tier: str = Form(""),
        evaluation_date: str = Form(""),
    ) -> JSONResponse:
        documents = [
            process_document_content(
                file.filename or "receipt.bin",
                file.file.read(),
                "batch_upload",
                employee_id=employee_id,
                employee_grade=employee_grade,
                city_tier=int(city_tier) if city_tier.strip().isdigit() else None,
                evaluation_date=evaluation_date.strip() or None,
            )
            for file in files
        ]
        return JSONResponse({"documents": documents}, status_code=201)

    @app.get("/api/documents")
    def list_documents() -> list[dict[str, Any]]:
        return storage.list_documents()

    def import_inbox_documents() -> JSONResponse:
        documents = [
            process_document_content(name, text.encode("utf-8"), "inbox_intake")
            for name, text in DEMO_INBOX_MESSAGES
        ]
        return JSONResponse({"documents": documents}, status_code=201)

    @app.post("/api/intake/inbox", status_code=201)
    def import_inbox() -> JSONResponse:
        return import_inbox_documents()

    @app.post("/api/intake/demo-inbox", status_code=201)
    def import_demo_inbox() -> JSONResponse:
        return import_inbox_documents()

    @app.post("/api/demo/reset")
    def reset_demo_data() -> dict[str, Any]:
        deleted = storage.reset_demo_data()
        return {
            "deleted": deleted,
            "message": "演示数据已重置，交易池与政策规则已保留。",
        }

    @app.get("/api/documents/{document_id}")
    def get_document(document_id: str) -> dict[str, Any]:
        try:
            return storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.get("/api/documents/{document_id}/original")
    def get_original_document(document_id: str) -> FileResponse:
        try:
            document = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        stored_path = Path(document["stored_path"])
        if not stored_path.exists() or not stored_path.is_file():
            raise HTTPException(status_code=404, detail="Original file not found")
        media_type = mimetypes.guess_type(document["filename"])[0] or "application/octet-stream"
        return FileResponse(
            stored_path,
            filename=document["filename"],
            media_type=media_type,
            content_disposition_type="inline",
        )

    @app.get("/api/documents/{document_id}/trace")
    def document_field_trace(document_id: str, field: str = "") -> dict[str, Any]:
        try:
            document = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        if not field:
            raise HTTPException(status_code=422, detail="field 不能为空")
        return {"document_id": document_id, **trace_field_in_ocr(document, field)}

    @app.get("/api/documents/{document_id}/review-actions")
    def document_review_actions(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return storage.list_review_actions(document_id)

    @app.post("/api/documents/{document_id}/review-actions")
    async def create_review_action(document_id: str, request: Request) -> dict[str, Any]:
        role, actor = require_reviewer_role(request)
        try:
            current = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        action = str(payload.get("action") or "").strip().lower()
        note = str(payload.get("note") or "").strip()
        assignee = str(payload.get("assignee") or "").strip()
        allowed_actions = {"claim", "assign", "comment", "request_info", "resolve", "reject", "approve_exception"}
        if action not in allowed_actions:
            raise HTTPException(status_code=422, detail="不支持的复核动作")
        if action in {"comment", "request_info"} and not note:
            raise HTTPException(status_code=422, detail="请填写复核意见")
        if action == "assign" and not assignee:
            raise HTTPException(status_code=422, detail="assign 需要 assignee")
        if action == "claim":
            assignee = actor
        if action == "reject":
            storage.abandon_review(document_id)
        elif action == "approve_exception":
            storage.record_policy_exception(document_id, note or "财务复核同意政策例外")
        review_status_map = {
            "claim": "claimed",
            "assign": "assigned",
            "comment": current.get("review_status") or "open",
            "request_info": "waiting_employee",
            "resolve": "resolved",
            "reject": "rejected",
            "approve_exception": "exception_approved",
        }
        assigned_to = assignee or (actor if action in {"claim", "resolve", "reject", "approve_exception"} else None)
        storage.update_document_review_state(
            document_id,
            assigned_to=assigned_to,
            review_status=review_status_map[action],
        )
        action_record = storage.add_review_action(
            document_id,
            actor=actor,
            role=role,
            action=action,
            note=note,
            assignee=assignee,
        )
        storage.record_audit_event(
            document_id,
            "review_workflow_action",
            f"复核协同：{action}",
            {
                "actor": actor,
                "role": role,
                "action": action,
                "note": note,
                "assignee": assignee or assigned_to or "",
            },
        )
        if action == "request_info":
            notifications.notify(
                kind="review",
                level="warning",
                title="财务要求补充材料",
                message=note[:260],
                document_id=document_id,
                link=f"/documents/{document_id}",
            )
        return {
            "document": storage.get_document(document_id),
            "review_action": action_record,
        }

    @app.post("/api/documents/{document_id}/verify-invoice")
    async def document_verify_invoice(document_id: str, request: Request) -> dict[str, Any]:
        try:
            document = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        raw = await request.body()
        payload: dict[str, Any] = {}
        if raw.strip():
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    payload = parsed
            except ValueError:
                payload = {}
        result = verify_invoice(document.get("fields") or {}, provider=payload.get("provider"))
        storage.update_document_verification(document_id, result)
        storage.record_audit_event(
            document_id,
            "invoice_verified",
            "发票查验已执行",
            {"provider": result.get("provider"), "status": result.get("status"), "valid": result.get("valid"), "message": result.get("message")},
        )
        policy_result = run_policy_check_for_document(document_id)
        if not result.get("valid"):
            notifications.notify(
                kind="risk",
                level="error",
                title="发票查验未通过",
                message=str(result.get("message") or "发票查验失败"),
                document_id=document_id,
                link=f"/documents/{document_id}",
            )
        return {
            "verification": result,
            "document": storage.get_document(document_id),
            "policy_result": policy_result,
        }

    @app.post("/api/documents/{document_id}/appeals", status_code=201)
    async def create_document_appeal(document_id: str, request: Request) -> JSONResponse:
        role, actor = actor_from_request(request)
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        reason = str(payload.get("reason") or "").strip()
        if not reason:
            raise HTTPException(status_code=422, detail="请填写申诉理由")
        requested_by = str(payload.get("requested_by") or actor).strip() or actor
        try:
            appeal = storage.create_appeal(document_id, reason=reason, requested_by=requested_by)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        notifications.notify(
            kind="appeal",
            level="warning",
            title="员工提交报销申诉",
            message=reason[:260],
            document_id=document_id,
            link=f"/documents/{document_id}",
        )
        return JSONResponse(appeal, status_code=201)

    @app.get("/api/documents/{document_id}/appeals")
    def document_appeals(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return storage.list_appeals(document_id)

    @app.post("/api/appeals/{appeal_id}/resolve")
    async def resolve_appeal(appeal_id: str, request: Request) -> dict[str, Any]:
        role, actor = require_reviewer_role(request)
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        status = str(payload.get("status") or "").strip().lower()
        resolution = str(payload.get("resolution") or "").strip()
        if status not in {"approved", "rejected"}:
            raise HTTPException(status_code=422, detail="status 必须为 approved 或 rejected")
        if not resolution:
            raise HTTPException(status_code=422, detail="请填写申诉处理意见")
        try:
            appeal = storage.resolve_appeal(appeal_id, status=status, resolution=resolution, resolved_by=actor)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Appeal not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        notifications.notify(
            kind="appeal",
            level="success" if status == "approved" else "info",
            title="员工申诉已处理",
            message=f"申诉结果：{status}；{resolution[:200]}",
            document_id=appeal["document_id"],
            link=f"/documents/{appeal['document_id']}",
        )
        return appeal

    @app.get("/api/documents/{document_id}/automation-runs")
    def document_automation_runs(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return storage.list_automation_runs(document_id)

    @app.post("/api/documents/{document_id}/confirm-not-duplicate")
    def confirm_not_duplicate(document_id: str) -> dict[str, Any]:
        try:
            return storage.confirm_not_duplicate(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/documents/{document_id}/escalate-policy")
    def escalate_policy(document_id: str) -> dict[str, Any]:
        try:
            return storage.escalate_policy_review(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/documents/{document_id}/policy-exception")
    async def policy_exception(document_id: str, request: Request) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        return storage.record_policy_exception(document_id, str(payload.get("reason") or ""))

    @app.post("/api/documents/{document_id}/abandon-review")
    def abandon_review(document_id: str) -> dict[str, Any]:
        try:
            return storage.abandon_review(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.get("/api/documents/{document_id}/action-plan")
    def document_action_plan(document_id: str) -> dict[str, Any]:
        try:
            document = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return {"steps": build_action_plan(document)}

    @app.get("/api/agent/config")
    def agent_config() -> dict[str, Any]:
        config = {
            "model": settings.llm_model,
            "thinking": settings.llm_thinking,
            "reasoning_effort": settings.llm_reasoning_effort,
        }
        enabled = bool(settings.llm_api_key)
        return {
            "enabled": enabled,
            "config": config,
            "agent_enabled": enabled,
            "agent_config": config,
        }

    @app.patch("/api/documents/{document_id}")
    async def patch_document(document_id: str, request: Request) -> dict[str, Any]:
        try:
            current = storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        fields_patch = payload.get("fields", payload)
        fields = merge_fields(current["fields"], fields_patch)
        validation = validate_invoice_fields(fields)
        snapshot = current.get("ai_fields_snapshot") or current.get("fields") or fields
        human_edits = compute_human_edits(snapshot, fields)
        intelligence = build_field_intelligence(
            fields,
            ocr_text=current["ocr_text"],
            source=current.get("extraction_source", "rules"),
        )
        active_policy = policy_store.get_active_policy()
        existing_documents = [doc for doc in storage.list_documents() if doc["id"] != document_id]
        risk_result = evaluate_risk(
            fields,
            existing_documents,
            document_id=document_id,
            file_sha256=current.get("file_sha256") or "",
            human_edits=human_edits,
            low_confidence_fields=intelligence["low_confidence_fields"],
            field_confidence=intelligence["field_confidence"],
            evaluation_date=current.get("evaluation_date") or business_today().isoformat(),
            policy=active_policy,
            company_profile=load_company_profile(),
            ignore_duplicates=False,
            employee_id=current.get("employee_id") or None,
        )
        if risk_result.get("duplicate_of"):
            validation["warnings"].append(f"疑似重复票据，已存在记录 {risk_result['duplicate_of']}")
        stage = decide_processing_stage(fields, intelligence, {"status": "warning" if not validation.get("valid") else "unchecked"})
        if risk_result.get("requires_review") or risk_result.get("blocking_findings"):
            stage = "needs_human_review"
        return storage.update_document_fields(
            document_id,
            fields,
            validation,
            field_confidence=intelligence["field_confidence"],
            field_sources=intelligence["field_sources"],
            low_confidence_fields=intelligence["low_confidence_fields"],
            processing_stage=stage,
            human_edits=human_edits,
            risk_result=risk_result,
        )

    @app.get("/api/transactions")
    def list_transactions() -> list[dict[str, Any]]:
        return storage.list_transactions()

    @app.post("/api/transactions/seed", status_code=201)
    def seed_transactions() -> JSONResponse:
        return JSONResponse(storage.seed_demo_transactions(), status_code=201)

    @app.post("/api/documents/{document_id}/match")
    def match_document(document_id: str) -> dict[str, Any]:
        try:
            document = ensure_document_read(document_id)["document"]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        result = score_transaction_match(document["fields"], storage.list_transactions())
        storage.update_document_match(document_id, result)
        infer_reimbursement_mode_from_match(document_id, result)
        return result

    @app.post("/api/documents/{document_id}/policy-check")
    def policy_check_document(document_id: str) -> dict[str, Any]:
        try:
            ensure_document_read(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return run_policy_check_for_document(document_id)

    @app.get("/api/documents/{document_id}/policy-evaluations")
    def document_policy_evaluations(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return policy_store.list_evaluations(document_id)

    @app.get("/api/policies")
    def list_policies() -> list[dict[str, Any]]:
        return policy_store.list_policies()

    @app.post("/api/policies/draft-from-document")
    async def draft_policy_from_document(
        file: UploadFile = File(...),
        name: str = Form(""),
        version: str = Form(""),
    ) -> dict[str, Any]:
        filename = Path(file.filename or "policy.md").name
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="政策文档为空")
        suffix = Path(filename).suffix.lower()
        if suffix in {".yaml", ".yml", ".json"}:
            text = content.decode("utf-8", errors="ignore")
            engine = "structured"
            warnings: list[str] = []
        else:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
                handle.write(content)
                temp_path = Path(handle.name)
            try:
                extracted = extract_text_from_file(temp_path)
                text = extracted.get("text") or ""
                engine = extracted.get("engine") or "unknown"
                warnings = list(extracted.get("warnings") or [])
            finally:
                temp_path.unlink(missing_ok=True)
        policies = policy_store.list_policies()
        active = next((item for item in policies if item.get("status") == "active"), None)
        suggested_version = suggest_next_version(str(active.get("version") if active else "1.0.0"))
        result = build_policy_draft(
            text,
            filename=filename,
            settings=settings,
            name=name,
            version=version or suggested_version,
            source_doc=filename,
        )
        return {
            **result,
            "warnings": warnings + list(result.get("warnings") or []),
            "text_engine": engine,
            "text_preview": text[:4000],
            "suggested_version": suggested_version,
        }

    @app.post("/api/policies/replay")
    async def replay_policies(request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        base_id = str(payload.get("base_policy_id") or "")
        target_id = str(payload.get("target_policy_id") or "")
        if not base_id or not target_id:
            raise HTTPException(status_code=422, detail="base_policy_id 与 target_policy_id 不能为空")
        scope = str(payload.get("scope") or "eval_cases")
        documents = None
        if scope in {"documents", "stored"}:
            documents = storage.list_documents()
            ids = payload.get("document_ids")
            if isinstance(ids, list) and ids:
                wanted = {str(item) for item in ids}
                documents = [doc for doc in documents if doc.get("id") in wanted]
        try:
            return replay_policy_change(
                policy_store,
                base_id,
                target_id,
                documents=documents,
                max_items=max(1, min(int(payload.get("limit") or 100), 300)),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc

    @app.get("/api/policies/{policy_id}/diff/{target_policy_id}")
    def policy_diff(policy_id: str, target_policy_id: str) -> dict[str, Any]:
        try:
            base = policy_store.get_policy(policy_id)
            target = policy_store.get_policy(target_policy_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc
        return diff_policies(base, target)

    @app.get("/api/policies/{policy_id}")
    def get_policy(policy_id: str) -> dict[str, Any]:
        try:
            return policy_store.get_policy(policy_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc

    @app.post("/api/policies", status_code=201)
    async def create_policy(request: Request) -> JSONResponse:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        try:
            created = policy_store.create_policy(payload)
        except PolicyValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse(created, status_code=201)

    @app.put("/api/policies/{policy_id}")
    async def update_policy(policy_id: str, request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        try:
            return policy_store.update_policy(policy_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc
        except PolicyValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/policies/{policy_id}/rules", status_code=201)
    async def add_policy_rule(policy_id: str, request: Request) -> JSONResponse:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        try:
            created = policy_store.add_rule(policy_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc
        except PolicyValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse(created, status_code=201)

    @app.put("/api/policies/{policy_id}/rules/{rule_id}")
    async def update_policy_rule(policy_id: str, rule_id: str, request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        try:
            return policy_store.update_rule(policy_id, rule_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy or rule not found") from exc
        except PolicyValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.delete("/api/policies/{policy_id}/rules/{rule_id}")
    def delete_policy_rule(policy_id: str, rule_id: str) -> dict[str, Any]:
        try:
            policy_store.delete_rule(policy_id, rule_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy or rule not found") from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"deleted": rule_id}

    @app.post("/api/policies/{policy_id}/activate")
    def activate_policy(policy_id: str) -> dict[str, Any]:
        try:
            return policy_store.activate_policy(policy_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc
        except PolicyValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/policies/{policy_id}/archive")
    def archive_policy(policy_id: str) -> dict[str, Any]:
        try:
            return policy_store.archive_policy(policy_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Policy not found") from exc
        except PolicyConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/policies/simulate")
    async def simulate_policy(request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        context = dict(payload.get("context") or {})
        raw_fields = payload.get("fields") or payload.get("ticket") or payload.get("document")
        if isinstance(raw_fields, dict) and "fields" in raw_fields and isinstance(raw_fields["fields"], dict):
            raw_fields = raw_fields["fields"]
        if not isinstance(raw_fields, dict):
            raw_fields = {
                key: value
                for key, value in payload.items()
                if key not in {"context", "policy_id", "evaluation_date", "with_risk"}
            }
        for key in ("evaluation_date", "nights", "days", "person_count", "total_reimbursement_amount", "city_tier", "grade", "employee_grade"):
            if key in payload and key not in context:
                context[key] = payload[key]
        policy_id = payload.get("policy_id") or context.get("policy_id")
        if policy_id:
            try:
                policy = policy_store.get_policy(str(policy_id))
            except KeyError as exc:
                raise HTTPException(status_code=404, detail="Policy not found") from exc
        else:
            policy = policy_store.get_active_policy()
        existing_documents = context.get("existing_documents") or []
        risk_result = evaluate_risk(
            raw_fields,
            existing_documents,
            file_sha256=str(payload.get("file_sha256") or context.get("file_sha256") or ""),
            human_edits=context.get("human_edits") or payload.get("human_edits") or [],
            low_confidence_fields=context.get("low_confidence_fields") or [],
            field_confidence=context.get("field_confidence") or payload.get("field_confidence") or {},
            evaluation_date=context.get("evaluation_date"),
            policy=policy,
            company_profile=load_company_profile(),
            ignore_duplicates=bool(context.get("ignore_duplicates")),
            employee_id=context.get("employee_id") or context.get("employee", {}).get("id") if isinstance(context.get("employee"), dict) else context.get("employee_id"),
            context={
                "employee_id": context.get("employee_id") or "",
                "department": context.get("department") or "",
                "cost_center": context.get("cost_center") or "",
                "project_code": context.get("project_code") or "",
            },
            invoice_verification=context.get("verification") or None,
        )
        context["risk_result"] = risk_result
        context["duplicate_of"] = risk_result.get("duplicate_of")
        if isinstance(context.get("employee"), dict):
            context.setdefault("employee_id", context["employee"].get("id") or "")
            context.setdefault("grade", context["employee"].get("grade") or "")
            context.setdefault("city_tier", context["employee"].get("city_tier"))
        policy_fields, fx_conversion = convert_fields_for_policy(raw_fields)
        result = evaluate_policy_rules(policy, policy_fields, context)
        result["risk_result"] = risk_result
        result["fx_conversion"] = fx_conversion
        result["risk_score"] = risk_result["risk_score"]
        result["risk_level"] = risk_result["risk_level"]
        result["policy_id"] = (policy or {}).get("id")
        result["policy_version"] = (policy or {}).get("version")
        result["simulated"] = True
        return result

    @app.post("/api/documents/{document_id}/reimbursement")
    async def set_document_reimbursement(document_id: str, request: Request) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        mode = payload.get("mode")
        info = payload.get("info") or {}
        if "info" in payload and not isinstance(info, dict):
            raise HTTPException(status_code=422, detail="info must be an object")
        mode_source = "manual" if mode is not None else None
        storage.update_document_reimbursement(
            document_id,
            mode=normalize_reimbursement_mode(mode) if mode is not None else None,
            mode_source=mode_source,
            info=info if "info" in payload else None,
        )
        run_policy_check_for_document(document_id)
        return storage.get_document(document_id)

    @app.patch("/api/documents/{document_id}/context")
    async def set_document_context(document_id: str, request: Request) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        return storage.update_document_context(document_id, payload)

    @app.get("/api/dashboard")
    def dashboard() -> dict[str, Any]:
        return build_dashboard(
            storage.list_documents(),
            storage.list_expense_records(),
            storage.list_all_audit_events(),
            agent_document_ids=storage.document_ids_with_agent_runs(),
        )

    @app.get("/api/audit/recent")
    def recent_audit(limit: int = 6) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        safe_limit = max(1, min(limit, 20))
        for event in reversed(storage.list_all_audit_events()):
            try:
                document = storage.get_document(event["document_id"])
                filename = document["filename"]
            except KeyError:
                filename = "未知票据"
            items.append(
                {
                    **event,
                    "document_filename": filename,
                    "agent_sentence": f"Agent 刚刚处理了 {filename}：{event['title']}",
                }
            )
            if len(items) >= safe_limit:
                break
        return items

    @app.get("/api/documents/{document_id}/audit")
    def document_audit(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return storage.list_audit_events(document_id)

    def _run_agent_events(document_id: str, user_instruction: str = "") -> Iterator[dict[str, Any]]:
        """观察-思考-行动闭环的唯一实现：边跑边 yield 进度事件。

        最后一定会 yield 一个 `{"type": "done", "run_id", "status", "plan", "steps"}`
        （文档不存在时改为 `{"type": "error", "detail": ...}`）。同步端点 `agent_run`
        和流式端点 `agent_run_stream` 都只是这份生成器的两种不同"消费方式"。
        """

        try:
            storage.get_document(document_id)
        except KeyError:
            yield {"type": "error", "detail": "Document not found"}
            return
        user_instruction = user_instruction.strip()
        if user_instruction:
            storage.record_audit_event(
                document_id,
                "agent_user_instruction",
                "用户补充了本轮 Agent 指令",
                {"message": user_instruction},
            )

        yield {
            "type": "tool_call_started",
            "tool_name": "extract_fields",
            "display_name": tool_display_name("extract_fields"),
        }
        try:
            read_result = ensure_document_read(document_id)
        except HTTPException as exc:
            yield {
                "type": "tool_call_finished",
                "tool_name": "extract_fields",
                "display_name": tool_display_name("extract_fields"),
                "status": "failed",
                "error": str(exc.detail),
                "summary": "票据原件读取失败，已停止本轮 Agent 处理。",
            }
            yield {"type": "error", "detail": str(exc.detail)}
            return
        read_document = read_result["document"]
        read_summary = "我已基于上传阶段 OCR 完成字段理解并回填结构化字段。"
        if read_result["already_read"]:
            read_summary = "票据字段已经理解过，我已复用现有 OCR 与字段结果。"
        if read_document.get("duplicate_of"):
            read_summary += " 发现疑似重复记录，后续将转入人工复核。"
        yield {
            "type": "tool_call_finished",
            "tool_name": "extract_fields",
            "display_name": tool_display_name("extract_fields"),
            "status": "completed",
            "summary": read_summary,
            "output": {
                "extraction_source": read_document.get("extraction_source"),
                "valid": read_document.get("validation", {}).get("valid"),
                "duplicate_of": read_document.get("duplicate_of"),
                "low_confidence_fields": read_document.get("low_confidence_fields", []),
            },
        }

        context = build_agent_context(document_id, user_instruction=user_instruction)
        document = context["document"]

        if not settings.llm_api_key:
            plan = build_rule_based_plan(document)
            if user_instruction:
                plan.goal = f"{plan.goal}（结合用户补充指令）"
                plan.observations.insert(0, f"用户补充指令：{user_instruction}")
            plan.observations.insert(0, "未启用真实 DeepSeek Agent，已进入规则兜底")
            plan.public_rationale = "未启用真实 DeepSeek Agent，系统使用确定性规则生成受控计划。"
            plan.source = "rules-fallback"
            plan_payload = plan.to_dict()
            run = storage.create_agent_run(
                document_id,
                plan_payload,
                model=settings.llm_model,
                thinking=settings.llm_thinking,
                reasoning_effort=settings.llm_reasoning_effort,
            )
            yield {"type": "plan_ready", "source": plan.source, "goal": plan.goal}
            yield from execute_plan_actions_stream(run["id"], document_id, plan_payload["next_actions"])
        else:
            run = storage.create_agent_run(
                document_id,
                {
                    "source": "deepseek-react-loop",
                    "goal": "DeepSeek Agent 正在执行观察-思考-行动闭环",
                    "observations": [],
                    "risk_level": "medium",
                    "next_actions": [],
                    "human_confirmation_required": False,
                    "public_rationale": "",
                },
                model=settings.llm_model,
                thinking=settings.llm_thinking,
                reasoning_effort=settings.llm_reasoning_effort,
            )
            yield {"type": "run_started", "run_id": run["id"]}

            def executor(action: dict[str, Any]) -> dict[str, Any]:
                return execute_agent_tool(document_id, run["id"], action)

            result = None
            for event in expense_agent.run_react_loop_stream(context, executor):
                if event["type"] == "result":
                    result = event["result"]
                else:
                    yield event

            if result.fallback:
                plan = build_rule_based_plan(storage.get_document(document_id))
                friendly_reason = humanize_llm_error(result.fallback_reason)
                technical_reason = sanitize_technical_detail(result.fallback_reason)
                plan.observations.insert(0, friendly_reason)
                plan.public_rationale = friendly_reason
                plan.source = "rules-after-llm-error"
                storage.update_agent_run_plan(run["id"], plan.to_dict())
                yield {
                    "type": "fallback_to_rules",
                    "message": friendly_reason,
                    "reason": technical_reason,
                }
                yield from execute_plan_actions_stream(run["id"], document_id, plan.to_dict()["next_actions"])
            else:
                storage.update_agent_run_plan(run["id"], result.plan.to_dict())

        steps = storage.list_agent_run_steps(run["id"])
        yield from ensure_submit_confirmation_step(run["id"], document_id, steps)
        steps = storage.list_agent_run_steps(run["id"])
        status = resolve_agent_run_status(document_id, steps)
        run = storage.update_agent_run_status(run["id"], status)
        plan_payload = {
            "goal": run["goal"],
            "observations": run["observations"],
            "risk_level": run["risk_level"],
            "next_actions": run["next_actions"],
            "human_confirmation_required": run["human_confirmation_required"],
            "public_rationale": run["public_rationale"],
            "source": run["source"],
        }
        yield {
            "type": "done",
            "run_id": run["id"],
            "status": run["status"],
            "plan": plan_payload,
            "steps": run["steps"],
        }

    @app.post("/api/documents/{document_id}/agent-run")
    def agent_run(document_id: str, payload: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
        user_instruction = normalize_agent_message(payload)
        final: dict[str, Any] | None = None
        for event in _run_agent_events(document_id, user_instruction=user_instruction):
            if event["type"] == "error":
                raise HTTPException(status_code=404, detail=event["detail"])
            if event["type"] == "done":
                final = event
        assert final is not None
        return {
            "run_id": final["run_id"],
            "status": final["status"],
            "plan": final["plan"],
            "steps": final["steps"],
        }

    @app.post("/api/documents/{document_id}/agent-run-stream")
    async def agent_run_stream(document_id: str, request: Request) -> StreamingResponse:
        user_instruction = await read_agent_message_from_request(request)

        def gen() -> Iterator[str]:
            for event in _run_agent_events(document_id, user_instruction=user_instruction):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/documents/{document_id}/agent-runs")
    def agent_runs(document_id: str) -> list[dict[str, Any]]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return storage.list_agent_runs(document_id)

    @app.post("/api/documents/{document_id}/agent-confirm")
    async def agent_confirm(document_id: str, request: Request) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        run_id = payload.get("run_id")
        try:
            run = storage.get_agent_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Agent run not found") from exc
        if run["document_id"] != document_id:
            raise HTTPException(status_code=409, detail="Agent run 与票据不匹配")
        if run["status"] != "waiting_confirmation":
            raise HTTPException(status_code=409, detail="当前 Agent 运行没有等待确认的高影响动作")

        storage.record_audit_event(
            document_id,
            "agent_confirmation_recorded",
            "人工已确认 Agent 高影响动作",
            {"run_id": run_id},
        )
        result = await run_in_threadpool(perform_browser_submission, document_id)
        storage.update_pending_agent_step(
            run_id,
            "submit_expense_form",
            "completed",
            output_payload=result,
        )
        final_status = "submitted" if result.get("success") and settings.run_automation else "confirmed_test_mode"
        storage.update_agent_run_status(run_id, final_status, confirmed=True)
        return result

    @app.post("/api/documents/{document_id}/agent-reject")
    async def agent_reject(document_id: str, request: Request) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        payload = await request.json()
        run_id = payload.get("run_id")
        reason = str(payload.get("reason") or "").strip() or "人工驳回，未提供原因"
        try:
            run = storage.get_agent_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Agent run not found") from exc
        if run["document_id"] != document_id:
            raise HTTPException(status_code=409, detail="Agent run 与票据不匹配")
        if run["status"] != "waiting_confirmation":
            raise HTTPException(status_code=409, detail="当前 Agent 运行没有等待确认的高影响动作")

        storage.record_audit_event(
            document_id,
            "agent_confirmation_rejected",
            "人工驳回了 Agent 的提交请求",
            {"run_id": run_id, "reason": reason},
        )
        storage.update_pending_agent_step(
            run_id,
            "submit_expense_form",
            "blocked",
            output_payload={"message": "人工驳回，未执行提交"},
            error=reason,
        )
        run = storage.update_agent_run_status(run_id, "needs_human_review")
        return {"run_id": run_id, "status": run["status"], "reason": reason}

    @app.post("/api/documents/{document_id}/submit")
    def submit_document(document_id: str) -> dict[str, Any]:
        try:
            storage.get_document(document_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return perform_browser_submission(document_id)

    @app.get("/api/expense-records")
    def list_expense_records() -> list[dict[str, Any]]:
        return storage.list_expense_records()

    @app.get("/expense/new", response_class=HTMLResponse)
    def expense_form(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "expense_form.html", {"request": request})

    @app.post("/expense/submit")
    def submit_expense_form(
        document_id: str = Form(""),
        document_type: str = Form(""),
        seller_name: str = Form(""),
        invoice_code: str = Form(""),
        invoice_number: str = Form(""),
        issue_date: str = Form(""),
        buyer_name: str = Form(""),
        buyer_tax_id: str = Form(""),
        subtotal_amount: str = Form(""),
        tax_amount: str = Form(""),
        total_amount: str = Form(""),
        category: str = Form(""),
        payment_method: str = Form(""),
        line_items: str = Form(""),
        notes: str = Form(""),
    ) -> RedirectResponse:
        fields = normalize_fields(
            {
                "document_id": document_id,
                "document_type": document_type,
                "seller_name": seller_name,
                "invoice_code": invoice_code,
                "invoice_number": invoice_number,
                "issue_date": issue_date,
                "buyer_name": buyer_name,
                "buyer_tax_id": buyer_tax_id,
                "subtotal_amount": subtotal_amount,
                "tax_amount": tax_amount,
                "total_amount": total_amount,
                "category": category,
                "payment_method": payment_method,
                "line_items": line_items,
                "notes": notes,
            }
        )
        fields["document_id"] = document_id
        record = storage.record_expense(fields)
        return RedirectResponse(f"/expense/success/{record['id']}", status_code=303)

    @app.get("/expense/success/{record_id}", response_class=HTMLResponse)
    def expense_success(request: Request, record_id: str) -> HTMLResponse:
        records = storage.list_expense_records()
        record = next((item for item in records if item["id"] == record_id), None)
        if not record:
            raise HTTPException(status_code=404, detail="Expense record not found")
        return templates.TemplateResponse(
            request, "expense_success.html", {"request": request, "record": record}
        )

    @app.api_route(
        "/{full_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def spa_fallback(request: Request, full_path: str) -> FileResponse:
        blocked_prefixes = ("api", "api/", "static", "static/", "expense", "expense/", "screenshots", "screenshots/", "health")
        if request.method != "GET" or full_path.startswith(blocked_prefixes):
            raise HTTPException(status_code=404, detail="Not found")
        return spa_shell()

    return app


app = create_app()
