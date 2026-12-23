# ReimburseGuard 智票风控 Agent DeepSeek API 配置说明

本文用于把ReimburseGuard 智票风控 Agent 的 LLM 抽取与 Agent 编排切换到 DeepSeek-V4-Pro。真实 API Key 不应写入 Markdown 文档或提交到代码仓库；请只放在本机环境变量、`.env.local` 或临时 PowerShell 会话中。

---

## 推荐配置

验收和申优默认使用 DeepSeek-V4-Pro 思考模式：

```powershell
$env:LLM_API_KEY = ""
$env:LLM_BASE_URL = "https://api.deepseek.com"
$env:LLM_MODEL = "deepseek-v4-pro"
$env:LLM_THINKING = "enabled"
$env:LLM_REASONING_EFFORT = "max"
$env:LLM_MAX_TOKENS = "4000"
```

把第一行的空字符串改成你自己的 Key，只在本机设置，不要写进文档：

```powershell
$env:LLM_API_KEY = ""
```

然后启动系统：

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## 本机 `.env.local`

如果你已经把 Key 迁移到 `.env.local`，请确认该文件只保存在本机，并且已被 `.gitignore` 忽略。系统启动时会读取 `.env.local`，但项目不会在页面、日志和测试输出中展示 Key。

示例结构：

```text
LLM_API_KEY=""
LLM_BASE_URL="https://api.deepseek.com"
LLM_MODEL="deepseek-v4-pro"
LLM_THINKING="enabled"
LLM_REASONING_EFFORT="max"
LLM_MAX_TOKENS="4000"
```

然后直接启动：

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## 为什么使用 V4-Pro 思考模式

DeepSeek 官方说明 V4-Pro 适合复杂 Agent 场景，思考模式支持 `reasoning_effort`。本项目的 Agent 不是只做字段抽取，而是要根据票据状态规划工具链：抽取、交易匹配、政策校验、人工复核、准备提交和浏览器自动化。

### 观察-思考-行动闭环（ReAct）

`ExpenseAgent.run_react_loop`（`app/agent.py`）实现的是真正的多轮工具调用闭环，而不是"一次性列清单再机械执行"：

1. 后端把票据上下文和白名单工具定义发给 DeepSeek-V4-Pro。
2. 模型每次只决定**下一步**要调用哪个安全工具；后端（`execute_agent_tool`）真实执行该工具，把**真实结果**（或失败原因）通过 `tool` 角色消息回灌给模型。
3. 模型基于真实观察结果决定重试、换工具、转人工复核，还是结束闭环——不再基于假设的结果提前规划整条链路。
4. 一旦模型选择高影响动作（`submit_expense_form`），后端立即停止追问模型，记录为待确认状态，等待人工在页面上点击确认后才会真正执行浏览器提交；确认后不再回到模型，避免了人工审批跨越对话轮次的复杂性。
5. 为防止死循环、控制成本，闭环最多执行 `max_tool_steps`（默认 6）步，超过上限会强制转人工复核。
6. 若 DeepSeek 调用本身失败（网络、鉴权、协议错误等），会整体回退到确定性规则兜底（`build_rule_based_plan`），保证流程始终可控。

### `reasoning_content` 的处理策略

按照 DeepSeek 官方文档：一旦某一轮发生了工具调用，这条 assistant 消息的 `reasoning_content` 必须在同一条对话链路的后续所有请求中原样回传，否则会返回 400 错误。本项目的处理方式：

- `reasoning_content` 只存活在 `run_react_loop` 一次 HTTP 请求生命周期内的内存 `messages` 列表里，按官方要求在闭环内部的后续轮次里原样回传。
- 闭环结束（无论是产出最终结论、命中高影响动作、还是达到步数上限）后，这个内存列表随请求一起被丢弃：**不写入数据库、不出现在审计日志、不展示在页面上**。
- 页面和审计留痕展示的始终是安全的、可公开的结构化字段（`goal` / `observations` / `public_rationale` 等），从不包含原始思维链内容。

项目采用的安全边界：

- DeepSeek 负责观察、思考、逐步选择白名单工具和生成公开解释。
- 后端负责校验工具白名单、真实执行业务逻辑、阻断高风险动作和写入审计。
- 浏览器提交属于高影响动作，必须人工确认后才允许执行。

---

## 无 Key 兜底

如果 `LLM_API_KEY` 为空，系统会进入规则兜底模式：

- 票据仍可上传和 OCR。
- 字段仍可用规则抽取。
- 交易匹配、政策校验、人工确认和 Playwright 自动填表仍可演示。
- 页面会提示“未启用真实 DeepSeek Agent，已进入规则兜底”。

前端“DeepSeek Agent 指挥台”会调用 `GET /api/agent/config` 展示当前模型、思考模式和思考强度；点击“一键让 Agent 处理下一步”时，页面会通过 `POST /api/documents/{id}/agent-run-stream` 接收实时事件流。这个设计让老师能看到 Agent 的计划、工具调用和等待人工确认过程，而不是只看到最后一个静态结果。

---

## 字段级置信度

启用 DeepSeek 后，字段抽取提示会要求模型输出 `field_confidence` 对象。后端不会直接把这个分数原样展示，而是再次融合以下确定性证据：

- OCR 原文中是否出现该字段或金额。
- 日期、发票号、税号、金额等格式是否合理。
- 金额 + 税额是否与价税合计一致。
- 字段是否属于当前票据类型的关键字段。

因此页面里的字段置信度会呈现真实差异：金额合计、日期、商户、发票号可能有不同分数；低置信度关键字段会触发人工复核，而不是被 Agent 盲目提交。

---

## 官方依据

- DeepSeek OpenAI 兼容地址：`https://api.deepseek.com`
- 推荐模型：`deepseek-v4-pro`
- 思考模式参数：`extra_body={"thinking":{"type":"enabled"}}`
- 思考强度：`reasoning_effort="high"` 或 `"max"`
- JSON 输出：`response_format={"type":"json_object"}`
- 思考模式不应依赖 `temperature`、`top_p`、`presence_penalty`、`frequency_penalty`
