from app.messages import humanize_llm_error, redact_secret, sanitize_technical_detail


def test_redact_secret_removes_api_key_fragments():
    raw = "Error code: 401 - Your api key: ****4000 is invalid, token " + "sk-" + "abcdef1234567890"

    cleaned = redact_secret(raw)

    assert "****4000" not in cleaned
    assert "sk-abcdef" not in cleaned
    assert "[已脱敏]" in cleaned


def test_humanize_llm_error_maps_authentication_to_friendly_message():
    message = humanize_llm_error(Exception("Authentication Fails, Your api key: ****4000 is invalid"))

    assert "AI 服务暂时不可用" in message
    assert "4000" not in message
    assert "Authentication" not in message


def test_sanitize_technical_detail_keeps_debug_value_but_redacts_secret():
    detail = sanitize_technical_detail("Request failed: " + "sk-" + "live-abc123456789 timeout")

    assert "Request failed" in detail
    assert "sk-live" not in detail
