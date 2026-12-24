from app.config import Settings, load_env_file
from app.llm import build_llm_request_options


def test_deepseek_thinking_enabled_request_uses_extra_body_without_temperature():
    settings = Settings(
        llm_base_url="https://api.deepseek.com",
        llm_model="deepseek-v4-pro",
        llm_thinking="enabled",
        llm_reasoning_effort="max",
    )

    options = build_llm_request_options(settings, [{"role": "user", "content": "json"}])

    assert options["model"] == "deepseek-v4-pro"
    assert options["response_format"] == {"type": "json_object"}
    assert options["extra_body"] == {"thinking": {"type": "enabled"}}
    assert options["reasoning_effort"] == "max"
    assert "temperature" not in options
    assert "top_p" not in options
    assert "presence_penalty" not in options
    assert "frequency_penalty" not in options


def test_settings_default_to_deepseek_v4_pro_agent_brain():
    settings = Settings.from_env(env_file=None)

    assert settings.llm_base_url == "https://api.deepseek.com"
    assert settings.llm_model == "deepseek-v4-pro"
    assert settings.llm_thinking == "enabled"
    assert settings.llm_reasoning_effort == "max"
    assert settings.llm_max_tokens == 4000


def test_settings_can_load_local_env_file(tmp_path):
    env_file = tmp_path / ".env.local"
    env_file.write_text(
        '\n'.join(
            [
                'LLM_API_KEY="local-key"',
                'LLM_MODEL="deepseek-v4-pro"',
                'LLM_THINKING="enabled"',
                'LLM_REASONING_EFFORT="max"',
            ]
        ),
        encoding="utf-8",
    )

    values = load_env_file(env_file)
    settings = Settings.from_env(env_file=env_file)

    assert values["LLM_API_KEY"] == "local-key"
    assert settings.llm_api_key == "local-key"


def test_non_thinking_llm_request_keeps_deterministic_temperature():
    settings = Settings(llm_model="gpt-4o-mini", llm_thinking="")

    options = build_llm_request_options(settings, [{"role": "user", "content": "json"}])

    assert options["model"] == "gpt-4o-mini"
    assert options["temperature"] == 0.1
    assert "extra_body" not in options


def test_explicitly_disabled_thinking_keeps_deterministic_temperature():
    settings = Settings(
        llm_model="deepseek-v4-pro",
        llm_thinking="disabled",
        llm_reasoning_effort="max",
    )

    options = build_llm_request_options(settings, [{"role": "user", "content": "json"}])

    assert options["temperature"] == 0.1
    assert options["extra_body"] == {"thinking": {"type": "disabled"}}
    assert "reasoning_effort" not in options
