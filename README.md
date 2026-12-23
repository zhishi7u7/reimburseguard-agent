# ExpenseFlow Agent / 智票 Agent

> Agentic Receipt Intelligence and Expense Automation  
> 智能票据理解、费用合规校验与报销流程自动化

智能票据处理与网页报销自动填表系统。系统支持上传票据时先完成 OCR/文本提取并进入处理队列，再由 Agent 理解 OCR 文本、抽取结构化字段、匹配交易、校验政策，人工确认后通过 Playwright 自动填写自建报销网页表单。

## 核心能力

- 智能费控控制台：首页按上传入口、票据队列、核心指标、运营分析串行展开，突出 Agent 成功率、异常票据、节省时间、处理漏斗和分类支出。
- 多入口采集：本地上传带真实进度、批量上传 API、收件箱采集导入；导入阶段完成 OCR 原文提取，队列即时高亮并等待 Agent 理解字段。
- OCR 先行、Agent 理解：上传阶段只做 OCR/文本提取，不提前抽取结构化字段、去重或提交；Agent 阶段负责字段理解、置信度、交易匹配、政策校验和提交编排。
- 真实字段级置信度：DeepSeek 返回字段自评置信度，后端再融合 OCR 命中、格式合法性和金额合计一致性，形成差异化字段置信度与低置信度复核提示。
- 票据证据快照：审核页优先展示原始票据大图/PDF 内联预览、关键事实、整体置信度和抽取来源，原始票据与 Playwright 截图可放大查看，非图片/PDF 可新标签打开。
- 友好消息净化：系统提示与业务备注分离，原始异常和密钥片段不会直接出现在用户可见文案中。
- 企业卡交易匹配：基于商户、日期、金额、类别匹配企业卡交易池。
- 政策 Agent：重复票据、金额上限、类别阈值、交易缺失、关键字段置信度校验。
- DeepSeek Agent 智能处理：V4-Pro 思考模式驱动观察-思考-行动闭环，逐步选择白名单工具、依据真实执行结果决策下一步，后端受控执行。
- 提交闭环保险丝：DeepSeek 若完成“匹配 / 政策 / 准备提交”后只给出口头结论，后端会在可提交态下补齐受控 `submit_expense_form` 待确认步骤，保证合规票据能走到人工确认、浏览器提交和留痕。
- 多轮 Agent 对话：工作台支持像代码 Agent 一样连续追加指令；用户输入会真实随 `/agent-run` 或 `/agent-run-stream` 进入本轮上下文并写入审计，而不是只显示在前端。
- Agent 实时可见：工作台左栏展示相位轨、工具调用和人工确认；右栏字段、交易、政策卡片会随当前工具呼吸高亮，明确显示 Agent 正在更新哪里。
- 人机协同复核：低置信度、缺字段、疑似重复或政策风险会进入分型人工复核卡片，可定位字段、确认非重复、重新校验、转交审批、说明例外原因或放弃处理，所有动作都会写入审计。
- 审计留痕：上传、抽取、匹配、政策校验、自动化提交全程记录。
- 可控自动化：政策拦截的票据禁止自动提交，合规票据由 Playwright 自动填表并截图；关闭浏览器自动化时也会生成“模拟提交成功”运行记录，保证验收留痕可见。
- 稳定演示治理：支持一键重置演示数据，重复演示前清空票据、运行和审计记录，保留交易池与政策规则。

## 运行

### 直接运行已构建版本

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000`。FastAPI 会直接服务已构建好的 React SPA：`/` 是聚焦上传 OCR、票据队列和核心指标的智能费控控制台，运营分析通过“查看更多数据”展开；`/documents/{id}` 是对标 Cursor / Claude Code 的“费控 Agent 工作台”——左栏是点击按钮后自主运行的实时轨迹（第一人称叙述 + 相位轨 + 工具调用卡片 + 内联审批 / 人工复核），右栏是被处理的票据“制品”（原件快照 / OCR 原文 / 字段 / 置信度 / 匹配 / 政策随 Agent 动作实时高亮更新）。新票据会先展示原件大图/PDF、OCR 原文和“等待 Agent 理解字段”占位，点击“让 Agent 处理”后才回填结构化字段；`/expense/new` 仍保留为 Playwright 自动填写的真实网页表单。

### 前端开发模式

```powershell
cd frontend
npm install
npm run dev
```

前端开发服务器会代理 `/api` 和 `/expense` 到 `http://127.0.0.1:8000`，因此后端仍需单独启动。修改前端后发布到后端静态目录：

```powershell
cd frontend
npm run build
```

## DeepSeek-V4-Pro Agent 配置

```powershell
$env:LLM_API_KEY=""
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_MODEL="deepseek-v4-pro"
$env:LLM_THINKING="enabled"
$env:LLM_REASONING_EFFORT="max"
$env:LLM_MAX_TOKENS="4000"
```

把 `LLM_API_KEY` 填成自己的 DeepSeek Key 后再启动服务。真实 Key 只放在本机环境变量或 `.env.local`，不要写入 Markdown 文档；系统启动时会读取 `.env.local`。有 Key 时，DeepSeek 会返回结构化字段和 `field_confidence`；后端会进一步融合 OCR、格式和金额一致性证据。无 Key 或鉴权失败时系统进入规则兜底模式，仍可完成上传、审核、匹配、政策校验和网页填表留痕。详细说明见 `docs/DeepSeek_API配置说明.md`。

## 实验数据

推荐使用 `samples/realistic/` 下的实验数据包。它包含企业电子账单凭证、出行收据、餐饮小票、住宿结算单、企业卡交易流水、收件箱采集记录和预期结果表。图片 OCR 需要 `rapidocr_onnxruntime`。

推荐申优演示路径：

1. 打开首页，先点击“演示数据”。如果刚演示过同一批票据，先点“重置演示数据”，避免重复票据影响主线。
2. 生成交易池并执行收件箱采集，票据会先完成 OCR，并以“待 Agent 理解字段”状态进入队列。
3. 打开一张票据进入 Agent 工作台；进入页面不会自动调用 Agent，方便先向老师展示原件和 OCR 原文。
4. 点一次“让 Agent 处理这张票据”，它基于上传阶段 OCR 完成字段理解，再自主走完各相位：匹配交易 → 政策校验 → 准备提交 → 提交前人工确认。
5. 在左栏观察第一人称叙述与相位轨自动滚动，右栏制品（字段 / 匹配卡 / 政策卡）会在工具开始时显示“Agent 正在更新此处”，完成后闪烁刷新。
6. 如需追问，在左栏底部输入“请重点核对金额”等指令；新一轮会追加到同一条对话中，旧轮次不会被清空，后端审计会记录该用户指令。
7. 在右栏票据快照里展示原始票据图片/PDF 预览、AI/规则来源徽章、整体置信度环；点击原始票据可放大核对证据。
8. 匹配失败、政策拦截、疑似重复或低置信度缺字段时 Agent 会标红停下，左栏出现分型“需要人工复核”卡片，可直接定位字段、确认非重复、重新校验、转交审批、说明例外原因或放弃本张。
9. 推进到提交时弹出审批窗口（Agent 意图 + 字段快照 + 行动计划 + 风险等级），可“批准提交”或“驳回并说明”。
10. 批准后查看“执行留痕”里的 Playwright 截图、执行日志和审计时间线；截图可放大作为验收证据。

如果页面出现错误提示，默认只展示中文友好文案；错误 Toast 可展开“技术详情”，但不会把原始 JSON 响应或密钥片段直接堆到页面上。

## 新增 API

- `GET /api/documents`
- `GET /api/documents/{id}/original`
- `POST /api/intake/inbox`
- `POST /api/intake/demo-inbox`
- `POST /api/demo/reset`
- `POST /api/documents/batch`
- `GET /api/transactions`
- `POST /api/transactions/seed`
- `POST /api/documents/{id}/match`
- `POST /api/documents/{id}/policy-check`
- `POST /api/documents/{id}/confirm-not-duplicate`
- `POST /api/documents/{id}/escalate-policy`
- `POST /api/documents/{id}/policy-exception`
- `POST /api/documents/{id}/abandon-review`
- `POST /api/documents/{id}/agent-run`（可选 JSON：`{"message":"本轮给 Agent 的补充指令"}`）
- `POST /api/documents/{id}/agent-run-stream`（SSE 流式版本，同样支持可选 `message`）
- `POST /api/documents/{id}/agent-confirm`
- `POST /api/documents/{id}/agent-reject`（人工驳回 Agent 的提交请求：留痕原因 + 状态回退，不触发提交）
- `GET /api/documents/{id}/agent-runs`
- `GET /api/documents/{id}/automation-runs`
- `GET /api/documents/{id}/action-plan`
- `GET /api/agent/config`
- `GET /api/dashboard`
- `GET /api/documents/{id}/audit`

## 测试

```powershell
python -m pytest tests -q

cd frontend
npm test -- --run
npm run build
```

---

## English

ExpenseFlow Agent is an agentic receipt intelligence and expense automation system. It performs OCR during intake, then lets a guarded AI agent interpret fields, match corporate-card transactions, evaluate expense policies, request human review when uncertainty is material, and submit an approved expense form through Playwright with an auditable execution trail.

### Why it is agentic

- **Observe:** reads OCR text, structured fields, confidence evidence, transaction candidates, policy results, and audit history.
- **Plan:** DeepSeek selects the next action according to the current expense state instead of following a fixed button sequence.
- **Act through tools:** the backend exposes a strict allowlist for extraction, matching, policy checks, review requests, submission preparation, and browser execution.
- **Respect boundaries:** irreversible browser submission requires explicit human confirmation; blocked policies and low-confidence critical fields stop autonomous progress.
- **Remain auditable:** plans, tool calls, decisions, confirmations, screenshots, and submission outcomes are recorded without persisting private chain-of-thought content.

### Main capabilities

- Image and PDF receipt intake with OCR-first processing
- DeepSeek-powered structured field interpretation with deterministic fallback rules
- Field-level confidence derived from model output, OCR evidence, format validation, and amount consistency
- Corporate-card transaction matching by merchant, date, amount, and category
- Policy checks for duplicates, limits, missing transactions, required fields, and confidence thresholds
- Dual expense modes: corporate-card reconciliation and employee out-of-pocket reimbursement
- Human review and policy-exception workflows
- Playwright browser submission with screenshots and execution logs
- FastAPI APIs, SQLite persistence, and a React single-page workspace

### Architecture

```text
Receipt / PDF / Inbox sample
          |
          v
   OCR and intake queue
          |
          v
 DeepSeek Agent planner <----> Guarded backend tools
          |                         |
          |              extraction / matching / policy
          v                         |
    Human confirmation <------------+
          |
          v
 Playwright expense submission
          |
          v
 Audit events, logs, and screenshots
```

### Quick start

Requirements: Python 3.11+, Node.js 18+ for frontend development, and a Chromium runtime for browser automation.

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. The backend serves the prebuilt React application. A DeepSeek key is optional: without one, the deterministic fallback path remains available.

### LLM configuration

Copy `.env.example` to `.env.local` and fill the key locally:

```text
LLM_API_KEY=""
LLM_BASE_URL="https://api.deepseek.com"
LLM_MODEL="deepseek-v4-pro"
LLM_THINKING="enabled"
LLM_REASONING_EFFORT="max"
```

Never commit `.env.local` or real financial documents. The included receipts and transaction records are synthetic fixtures.

### Development and tests

```powershell
python -m pytest tests -q

cd frontend
npm install
npm test -- --run
npm run build
```

### Project status and scope

This repository is a reference implementation for controlled expense-agent workflows. It does not connect to a real bank, corporate email account, ERP, payment system, or production reimbursement platform. Integrations and policies must be reviewed and hardened before production use.

## License

Released under the [MIT License](LICENSE).
