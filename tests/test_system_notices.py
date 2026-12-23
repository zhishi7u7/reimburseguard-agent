from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def build_client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "app.db",
        upload_dir=tmp_path / "uploads",
        screenshot_dir=tmp_path / "screenshots",
        run_automation=False,
        llm_api_key="",
    )
    return TestClient(app)


def test_unsupported_file_warning_goes_to_system_notices_not_business_notes(tmp_path):
    client = build_client(tmp_path)

    response = client.post(
        "/api/documents",
        files={"file": ("receipt.xyz", b"not a supported receipt", "application/octet-stream")},
    )

    assert response.status_code == 201
    created = response.json()
    client.post(f"/api/documents/{created['id']}/agent-run")
    payload = client.get(f"/api/documents/{created['id']}").json()
    assert payload["system_notices"]
    assert "暂不支持 .xyz 文件" in payload["system_notices"][0]["message"]
    assert payload["fields"]["notes"] == []


def test_user_visible_response_does_not_expose_llm_exception_details(tmp_path, monkeypatch):
    from app.llm import FieldExtractor

    def explode(self, ocr_text: str):
        return {
            "fields": {
                "seller_name": "上海智造科技有限公司",
                "total_amount": 109,
                "notes": [],
            },
            "source": "rules-after-llm-error",
            "system_notices": [
                {
                    "level": "warning",
                    "message": "AI 服务暂时不可用，已自动切换到稳定模式继续处理，不影响提交流程。",
                    "technical_detail": "Authentication Fails, Your api key: ****4000 is invalid",
                }
            ],
        }

    monkeypatch.setattr(FieldExtractor, "extract", explode)
    client = build_client(tmp_path)

    response = client.post(
        "/api/documents",
        files={"file": ("invoice.txt", "销售方名称: 上海智造科技有限公司\n价税合计 ￥109.00".encode("utf-8"), "text/plain")},
    )

    created = response.json()
    client.post(f"/api/documents/{created['id']}/agent-run")
    payload = client.get(f"/api/documents/{created['id']}").json()
    visible_text = str(payload["fields"]) + str(payload["system_notices"])
    assert "Authentication" not in visible_text
    assert "****4000" not in visible_text
    assert payload["system_notices"][0]["technical_detail"]
