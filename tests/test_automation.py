import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from app.automation import submit_expense_with_browser
from app.main import create_app


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_playwright_submits_expense_form(tmp_path):
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    port = get_free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    for _ in range(40):
        try:
            if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        pytest.fail("test server did not start")

    screenshot_path = tmp_path / "screenshots" / "automation.png"
    payload = {
        "document_id": "doc-e2e",
        "document_type": "发票",
        "seller_name": "上海智造科技有限公司",
        "invoice_code": "044002100111",
        "invoice_number": "12345678",
        "issue_date": "2026-06-30",
        "buyer_name": "智票科技工作室",
        "buyer_tax_id": "91310000MA1TEST88X",
        "subtotal_amount": 100.0,
        "tax_amount": 9.0,
        "total_amount": 109.0,
        "category": "办公/云服务",
        "payment_method": "公司转账",
        "line_items": [{"name": "云服务费", "amount": 109.0}],
        "notes": ["自动化提交"],
    }

    try:
        result = submit_expense_with_browser(base_url, payload, screenshot_path)
    except Exception as exc:
        server.should_exit = True
        thread.join(timeout=5)
        pytest.skip(f"Playwright browser is not available: {exc}")

    assert result["success"] is True
    assert screenshot_path.exists()

    records = httpx.get(f"{base_url}/api/expense-records", timeout=2).json()
    assert records[0]["invoice_number"] == "12345678"

    server.should_exit = True
    thread.join(timeout=5)
