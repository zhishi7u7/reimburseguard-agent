from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


SAMPLE_TEXT = """
增值税电子普通发票
发票代码: 044002100111
发票号码: 12345678
开票日期: 2026年06月30日
销售方名称: 上海智造科技有限公司
购买方名称: 智票科技工作室
纳税人识别号: 91310000MA1TEST88X
金额 ￥100.00
税额 ￥9.00
价税合计 ￥109.00
项目名称: 云服务费
"""


def build_client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    return TestClient(app)


def test_console_renders_spa_shell(tmp_path):
    client = build_client(tmp_path)

    page = client.get("/")

    assert page.status_code == 200
    assert '<div id="root">' in page.text


def test_review_page_renders_spa_shell(tmp_path):
    client = build_client(tmp_path)
    created = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", SAMPLE_TEXT.encode("utf-8"), "text/plain")},
    ).json()

    page = client.get(f"/documents/{created['id']}")

    assert page.status_code == 200
    assert '<div id="root">' in page.text
