from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


@dataclass
class Settings:
    database_path: Path = Path("data/app.db")
    upload_dir: Path = Path("data/uploads")
    screenshot_dir: Path = Path("data/screenshots")
    app_base_url: str = "http://127.0.0.1:8000"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-v4-pro"
    llm_thinking: str = "enabled"
    llm_reasoning_effort: str = "max"
    llm_max_tokens: int = 4000
    run_automation: bool = True

    @classmethod
    def from_env(cls, env_file: Path | None = Path(".env.local")) -> "Settings":
        file_values = load_env_file(env_file) if env_file else {}

        def env_value(name: str, default: str = "") -> str:
            return os.getenv(name) or file_values.get(name, default)

        def env_int(name: str, default: int) -> int:
            raw = env_value(name, "").strip()
            if not raw:
                return default
            try:
                return int(raw)
            except ValueError:
                return default

        return cls(
            database_path=Path(env_value("APP_DATABASE_PATH", "data/app.db")),
            upload_dir=Path(env_value("APP_UPLOAD_DIR", "data/uploads")),
            screenshot_dir=Path(env_value("APP_SCREENSHOT_DIR", "data/screenshots")),
            app_base_url=env_value("APP_BASE_URL", "http://127.0.0.1:8000"),
            llm_api_key=env_value("LLM_API_KEY") or env_value("DEEPSEEK_API_KEY") or env_value("OPENAI_API_KEY"),
            llm_base_url=env_value("LLM_BASE_URL", "https://api.deepseek.com"),
            llm_model=env_value("LLM_MODEL", "deepseek-v4-pro"),
            llm_thinking=env_value("LLM_THINKING", "enabled").strip().lower(),
            llm_reasoning_effort=env_value("LLM_REASONING_EFFORT", "max").strip().lower(),
            llm_max_tokens=env_int("LLM_MAX_TOKENS", 4000),
            run_automation=env_value("RUN_AUTOMATION", "1") != "0",
        )
