"""Populate a local showcase database with the 30 synthetic evaluation cases.

This script is only for screenshots/manual demos. It never reads real receipts
and it never uses a real LLM key.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app
from app.schemas import normalize_fields
from app.validation import validate_invoice_fields
from eval.run import load_cases


def prepare(database_path: Path, upload_dir: Path, screenshot_dir: Path) -> None:
    for path in (database_path, Path(f"{database_path}-wal"), Path(f"{database_path}-shm")):
        if path.exists():
            path.unlink()
    import shutil

    for directory in (upload_dir, screenshot_dir):
        if directory.exists():
            shutil.rmtree(directory)
    os.environ["APP_TODAY"] = "2026-12-20"
    app = create_app(
        database_path=database_path,
        upload_dir=upload_dir,
        screenshot_dir=screenshot_dir,
        run_automation=False,
        llm_api_key="",
    )
    client = TestClient(app)
    storage = app.state.storage
    cases_dir = Path("eval/cases")
    for case in load_cases(cases_dir):
        context = case.get("context") or {}
        employee = case.get("employee") or {}
        for doc in context.get("existing_documents") or []:
            existing_fields = normalize_fields(doc.get("fields") or {})
            storage.create_document(
                document_id=str(doc.get("id")),
                filename=f"history_{doc.get('id')}.txt",
                stored_path=upload_dir / f"history_{doc.get('id')}.txt",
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
                status="submitted",
                employee_id=str(doc.get("employee_id") or ""),
                source_channel="showcase_history",
            )
        for tx in context.get("transactions") or []:
            storage.upsert_transaction(tx)
        document_path = cases_dir / case["documents"][0]
        created = client.post(
            "/api/documents",
            files={"file": (document_path.name, document_path.read_bytes(), "image/png")},
            data={
                "employee_id": str(employee.get("id") or ""),
                "employee_grade": str(employee.get("grade") or ""),
                "city_tier": str(employee.get("city_tier") if employee.get("city_tier") is not None else ""),
                "evaluation_date": str(context.get("evaluation_date") or "2026-12-20"),
            },
        )
        if created.status_code != 201:
            raise RuntimeError(f"upload failed for {case['id']}: {created.text[:200]}")
        document_id = created.json()["id"]
        ctx_patch = {key: context[key] for key in ("nights", "days", "person_count", "total_reimbursement_amount") if context.get(key) is not None}
        if ctx_patch:
            client.patch(f"/api/documents/{document_id}/context", json=ctx_patch)
        mode_payload = {"mode": case.get("mode") or "unset"}
        if mode_payload["mode"] == "personal":
            mode_payload["info"] = context.get("reimbursement_info") or {}
        client.post(f"/api/documents/{document_id}/reimbursement", json=mode_payload)
        client.post(f"/api/documents/{document_id}/agent-run", json={})
        if context.get("human_edits"):
            client.patch(f"/api/documents/{document_id}", json={"fields": context["human_edits"]})
        client.post(f"/api/documents/{document_id}/policy-check")
    # Historical helper documents are excluded from the showcase queue; their
    # evidence ids remain visible in the risk records.
    with storage.connect() as conn:
        history_ids = [
            row["id"]
            for row in conn.execute("SELECT id FROM documents WHERE filename LIKE 'history_%'").fetchall()
        ]
        for table in ("audit_events", "policy_results", "policy_evaluations", "automation_runs", "agent_runs", "agent_run_steps", "expense_records"):
            for doc_id in history_ids:
                conn.execute(f"DELETE FROM {table} WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE filename LIKE 'history_%'")
    print(f"showcase database ready: {database_path} with {len(storage.list_documents())} documents")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default="data/showcase.db")
    parser.add_argument("--uploads", default="data/showcase_uploads")
    parser.add_argument("--screenshots", default="data/showcase_screenshots")
    args = parser.parse_args()
    prepare(Path(args.database), Path(args.uploads), Path(args.screenshots))


if __name__ == "__main__":
    main()
