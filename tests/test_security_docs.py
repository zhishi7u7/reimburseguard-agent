from pathlib import Path


def test_deepseek_docs_do_not_store_real_api_key():
    doc = Path("docs/DeepSeek_API配置说明.md").read_text(encoding="utf-8")

    non_empty_key_lines = [
        line
        for line in doc.splitlines()
        if "LLM_API_KEY" in line and '""' not in line and "你的" not in line and "空" not in line
    ]

    assert len(non_empty_key_lines) == 0
