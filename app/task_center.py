from __future__ import annotations

import json
import os
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .config import Settings
from .storage import Storage


class NotificationCenter:
    """Persist in-app notifications and optionally forward them to a webhook."""

    def __init__(self, storage: Storage, settings: Settings):
        self.storage = storage
        self.settings = settings

    def notify(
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
        record = self.storage.create_notification(
            kind=kind,
            title=title,
            message=message,
            level=level,
            document_id=document_id,
            task_id=task_id,
            link=link,
        )
        webhook_url = os.getenv("NOTIFY_WEBHOOK_URL", "").strip()
        if webhook_url:
            payload = {
                "kind": kind,
                "level": level,
                "title": title,
                "message": message,
                "document_id": document_id,
                "task_id": task_id,
                "link": link,
            }

            def send() -> None:
                try:
                    request = urllib.request.Request(
                        webhook_url,
                        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(request, timeout=3):
                        pass
                except Exception:
                    # Notification delivery must never fail the business request.
                    return

            threading.Thread(target=send, daemon=True).start()
        return record


class TaskCenter:
    """Small in-process executor with persistent task items in SQLite."""

    def __init__(self, storage: Storage, notifications: NotificationCenter, *, max_workers: int = 2):
        self.storage = storage
        self.notifications = notifications
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="rg-task")
        self._cancel_requested: set[str] = set()
        self._lock = threading.Lock()
        self._closed = False

    def submit(
        self,
        task_id: str,
        handler: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("任务中心已关闭")
        task = self.storage.get_task(task_id)
        self.storage.update_task(task_id, status="queued", error="")
        self.executor.submit(self._run, task_id, task["items"], task["payload"], handler)
        return self.storage.get_task(task_id)

    def cancel(self, task_id: str) -> dict[str, Any]:
        task = self.storage.get_task(task_id)
        if task["status"] in {"completed", "partial", "failed", "cancelled"}:
            return task
        with self._lock:
            self._cancel_requested.add(task_id)
        return self.storage.update_task(task_id, status="cancelling")

    def retry(
        self,
        task_id: str,
        handler: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        task = self.storage.get_task(task_id)
        retryable = [item for item in task["items"] if item["status"] == "failed"]
        if not retryable:
            return task
        for item in retryable:
            self.storage.update_task_item(task_id, item["id"], status="pending", message="等待重试")
        completed = sum(1 for item in task["items"] if item["status"] == "completed")
        failed = sum(1 for item in task["items"] if item["status"] == "failed" and item["id"] not in {x["id"] for x in retryable})
        self.storage.update_task(task_id, status="queued", completed=completed, failed=failed, error="")
        updated = self.storage.get_task(task_id)
        pending = [item for item in updated["items"] if item["status"] == "pending"]
        self.executor.submit(self._run, task_id, pending, updated["payload"], handler)
        return self.storage.get_task(task_id)

    def _run(
        self,
        task_id: str,
        items: list[dict[str, Any]],
        payload: dict[str, Any],
        handler: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    ) -> None:
        self.storage.update_task(task_id, status="running")
        completed = 0
        failed = 0
        results: list[dict[str, Any]] = []
        for item in items:
            with self._lock:
                cancelled = task_id in self._cancel_requested
            if cancelled:
                break
            try:
                outcome = handler(item, payload) or {}
                document_id = str(outcome.get("document_id") or item.get("document_id") or "") or None
                message = str(outcome.get("message") or "处理完成")
                self.storage.update_task_item(
                    task_id,
                    item["id"],
                    status="completed",
                    document_id=document_id,
                    message=message,
                )
                completed += 1
                results.append({"item_id": item["id"], "name": item["name"], "status": "completed", "document_id": document_id, "message": message})
                self.storage.update_task(task_id, completed=completed, failed=failed, result={"items": results})
            except Exception as exc:
                message = str(exc)[:500]
                self.storage.update_task_item(task_id, item["id"], status="failed", message=message)
                failed += 1
                results.append({"item_id": item["id"], "name": item["name"], "status": "failed", "message": message})
                self.storage.update_task(task_id, completed=completed, failed=failed, result={"items": results})

        with self._lock:
            cancelled = task_id in self._cancel_requested
            self._cancel_requested.discard(task_id)
        if cancelled:
            status = "cancelled"
        elif failed == 0:
            status = "completed"
        elif completed > 0:
            status = "partial"
        else:
            status = "failed"
        task = self.storage.update_task(task_id, status=status, completed=completed, failed=failed, result={"items": results})
        level = "success" if status == "completed" else "warning" if status in {"partial", "cancelled"} else "error"
        self.notifications.notify(
            kind="task",
            level=level,
            title=f"后台任务{ {'completed':'已完成','partial':'部分完成','failed':'失败','cancelled':'已取消'}.get(status,status) }",
            message=f"{task['type']}：成功 {completed}，失败 {failed}，共 {task['total']} 项",
            task_id=task_id,
            link="/tasks",
        )

    def shutdown(self) -> None:
        self._closed = True
        self.executor.shutdown(wait=False, cancel_futures=True)
