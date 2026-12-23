from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .schemas import line_items_to_text, normalize_fields


def submit_expense_with_browser(
    base_url: str, payload: dict[str, Any], screenshot_path: Path, headless: bool = True
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    fields = normalize_fields(payload)
    fields["document_id"] = payload.get("document_id", "")
    screenshot_path = Path(screenshot_path)
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    log: list[str] = []
    started_at = datetime.now().isoformat(timespec="seconds")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        try:
            url = f"{base_url.rstrip('/')}/expense/new"
            log.append(f"打开报销表单: {url}")
            page.goto(url, wait_until="networkidle")

            for key in (
                "document_id",
                "document_type",
                "seller_name",
                "invoice_code",
                "invoice_number",
                "issue_date",
                "buyer_name",
                "buyer_tax_id",
                "category",
                "payment_method",
            ):
                page.fill(f"[name='{key}']", str(fields.get(key) or ""))

            for key in ("subtotal_amount", "tax_amount", "total_amount"):
                value = fields.get(key)
                page.fill(f"[name='{key}']", "" if value is None else f"{float(value):.2f}")

            page.fill("[name='line_items']", line_items_to_text(fields.get("line_items")))
            page.fill("[name='notes']", "\n".join(fields.get("notes") or []))
            log.append("字段填写完成")

            page.click("[data-testid='submit-expense']")
            page.wait_for_selector("[data-testid='success']", timeout=10000)
            page.screenshot(path=str(screenshot_path), full_page=True)
            log.append(f"提交成功，截图: {screenshot_path}")
            return {
                "success": True,
                "log": log,
                "started_at": started_at,
                "completed_at": datetime.now().isoformat(timespec="seconds"),
                "screenshot_path": str(screenshot_path),
            }
        except Exception:
            page.screenshot(path=str(screenshot_path), full_page=True)
            raise
        finally:
            browser.close()

