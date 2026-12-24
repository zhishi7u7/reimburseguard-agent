"""Capture README screenshots from the running showcase server."""

from __future__ import annotations

import os
import re
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets" / "screenshots"
BASE = os.getenv("SHOWCASE_URL", "http://127.0.0.1:8000")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    documents = httpx.get(f"{BASE}/api/documents", timeout=30).json()
    by_filename = {doc["filename"]: doc for doc in documents}
    required = ["over_02.png", "tamper_01.png"]
    missing = [name for name in required if name not in by_filename]
    if missing:
        raise SystemExit(f"missing showcase documents: {missing}; run scripts/prepare_showcase.py first")
    over_id = by_filename["over_02.png"]["id"]
    tamper_id = by_filename["tamper_01.png"]["id"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1024},
            device_scale_factor=1.5,
            locale="zh-CN",
        )
        page = context.new_page()

        page.goto(f"{BASE}/", wait_until="networkidle")
        page.get_by_role("heading", name="票据队列").wait_for()
        page.wait_for_timeout(800)
        page.screenshot(path=str(OUT / "01_dashboard.png"))

        page.get_by_role("button", name="查看更多数据").click()
        page.get_by_role("heading", name="风险分布").wait_for()
        page.locator("section.metric-grid").first.scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, -90)")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "01b_dashboard_metrics.png"))
        page.locator(".risk-distribution-panel").scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, -100)")
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "05_dashboard_risk.png"))

        page.goto(f"{BASE}/policies", wait_until="networkidle")
        page.get_by_role("heading", name="政策中心").wait_for()
        page.get_by_role("heading", name="ReimburseGuard 默认费用报销政策").wait_for()
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "02_policy_center.png"))

        page.get_by_role("button", name=re.compile(r"^选择票据：")).click()
        page.locator(".glass-select-menu .glass-select-option").filter(has_text="over_02.png").click()
        page.get_by_role("button", name="开始试算").click()
        page.get_by_text("命中 1 条规则").wait_for()
        page.locator(".policy-simulator").scroll_into_view_if_needed()
        page.wait_for_timeout(600)
        page.screenshot(path=str(OUT / "02b_policy_simulator.png"))

        page.goto(f"{BASE}/documents/{tamper_id}", wait_until="networkidle")
        page.get_by_role("heading", name="智票风控 Agent 工作台").wait_for()
        risk_panel = page.locator(".risk-panel")
        risk_panel.wait_for()
        risk_panel.scroll_into_view_if_needed()
        page.wait_for_timeout(700)
        page.evaluate("document.querySelector('.workbench-header').style.visibility = 'hidden'")
        risk_panel.screenshot(path=str(OUT / "03_risk_panel.png"))
        page.evaluate("document.querySelector('.workbench-header').style.visibility = ''")
        page.screenshot(path=str(OUT / "03_review_risk.png"))

        report_page = context.new_page()
        report_page.goto((ROOT / "docs" / "eval_report.html").resolve().as_uri(), wait_until="load")
        report_page.wait_for_timeout(400)
        report_page.screenshot(path=str(OUT / "04_eval_report.png"))
        browser.close()
    print(f"screenshots written to {OUT}")


if __name__ == "__main__":
    main()
