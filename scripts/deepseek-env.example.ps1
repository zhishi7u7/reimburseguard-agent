# DeepSeek-V4-Pro Agent config for Zhipiao Agent.
# Fill LLM_API_KEY locally before starting uvicorn. Do not commit real keys.

$env:LLM_API_KEY = ""
$env:LLM_BASE_URL = "https://api.deepseek.com"
$env:LLM_MODEL = "deepseek-v4-pro"

# Thinking mode is the default for controlled enterprise Agent planning.
$env:LLM_THINKING = "enabled"
$env:LLM_REASONING_EFFORT = "max"
$env:LLM_MAX_TOKENS = "4000"

Write-Host "DeepSeek-V4-Pro Agent env loaded. Fill LLM_API_KEY locally before using real Agent planning."
