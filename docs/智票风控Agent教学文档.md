# ReimburseGuard 智票风控 Agent 教学文档

_面向人工智能应用项目实训验收答辩 · 最后验证：2026-07-10 · 适合验收前快速理解和讲解_

---

## 📋 项目总览

### 一句话介绍

ReimburseGuard 智票风控 Agent 是一个面向企业费用报销与企业卡核销场景的智能票据处理系统。用户上传发票或小票后，系统先保存原件并完成 OCR 原文提取；进入工作台后，由用户点击按钮让 Agent 理解字段、计算字段置信度、判断“企业卡核销/个人垫付”模式、匹配企业卡交易或采集收款信息、执行报销政策校验，并在合规且人工确认后使用浏览器自动化填写报销网页表单。

### 验收时要讲清楚的主线

你可以把整个项目讲成一句完整业务链路：

> 一张票据进入系统后先完成 OCR 原文提取，Agent 在你点击按钮后读懂字段，再判断是否可信、找对应交易、检查是否合规，最后像人一样打开网页表单完成报销提交，并留下完整审计证据。

### 项目属于方向一的原因

| 方向一要求 | 本项目对应实现 |
| ---------- | -------------- |
| 理解自然语言/非结构化输入 | OCR/文本提取 + LLM/规则抽取票据字段 |
| 自动操作软件和工作流 | Playwright 自动打开网页并填写报销表单 |
| 工具调用能力 | 调用 OCR、LLM、SQLite、浏览器自动化 |
| 办公效率工具 | 自动处理报销票据，减少人工录入和检查 |
| 人机协同 | 低置信度或政策异常时进入人工审核 |

---

## 🎯 你需要掌握的验收重点

### 老师最可能关注什么

1. 系统是否能现场运行
2. 是否有完整业务闭环
3. 是否真的用了 AI/Agent 思路
4. 是否有技术难度，而不是普通表单系统
5. 是否考虑了异常、审核、安全和可解释性
6. 是否能说清楚代码结构和关键实现

### 本项目最值得展示的亮点

| 亮点 | 展示方式 | 你要解释的价值 |
| ---- | -------- | -------------- |
| 智能费控控制台 | 首页指标卡（Agent 成功率、异常票据、节省时间）和“查看更多数据”里的处理漏斗 | 不是单文件识别，而是完整办公系统 |
| 收件箱采集 | 演示数据区点击“收件箱采集” | 模拟大厂产品的自动采集入口 |
| 字段置信度 | 工作台右栏制品面板的字段置信度区 | 让 AI 结果可解释，可复核 |
| 企业卡交易匹配 | Agent 自主执行匹配，右栏匹配卡实时刷新（也可点“重新匹配”干预） | 模拟报销系统中的票据-交易对账 |
| 报销模式双通道 | 右栏“报销模式”卡可自动判定或人工切换 | 同时支持公司卡消费核销和员工个人垫付报销 |
| 政策 Agent | Agent 自主执行政策校验，右栏政策卡刷新（也可点“重新校验”干预） | 自动判断是否重复、超额、缺字段 |
| 浏览器自动填表 | 提交确认窗口点“批准提交”后由 Playwright 执行 | 体现方向一的软件自动操作能力 |
| 审计时间线 | 工作台下方“执行留痕”区的审计时间线（可滚动） | 说明系统可追溯、可验收、可审计 |

### 企业报销双通道怎么理解

企业费用系统里，“报销”通常有两类路径：

| 模式 | 真实业务含义 | 系统怎么处理 |
| ---- | ------------ | ------------ |
| 企业卡核销 | 员工刷公司发的企业卡，钱已经从公司账户或企业卡额度里出去了；员工提交票据是为了证明这笔公司卡消费真实、合规 | Agent 用商户、日期、金额匹配企业卡交易池；匹配成功后走政策校验和提交 |
| 个人垫付报销 | 员工先用自己的微信、支付宝、银行卡或现金付款，之后把票据提交给公司申请打款 reimbursement | Agent 不强制要求企业卡交易匹配，但必须填写报销人姓名、收款账户号和开户行/渠道 |

答辩时可以这样说：

> 严格讲，公司卡那条更像费用核销或对账；个人先付款那条才是狭义报销。本项目把两种企业费用处理都放在同一个 Agent 流程里，符合真实费控系统的产品形态。

---

## 📚 系统架构

系统是一个单体式 Python Web 应用，但内部按照模块拆分：Web 层负责页面和 API，智能层负责抽取、匹配、政策判断，自动化层负责浏览器操作，存储层负责 SQLite 数据。

```mermaid
flowchart TB
    accTitle: Zhipiao Agent Architecture
    accDescr: High-level architecture of Zhipiao Agent showing the browser UI, FastAPI app, intelligence services, browser automation, and SQLite storage.

    user([👤 验收用户]) --> web[🌐 中文 Web 界面]
    web --> api[🌐 FastAPI 路由]

    subgraph intelligence ["🧠 智能处理层"]
        ocr[🔍 OCR/文本提取]
        extract[🧠 LLM/规则字段抽取]
        confidence[📊 字段置信度]
        match[💰 企业卡交易匹配]
        policy[🛡️ 政策 Agent]
    end

    subgraph automation ["⚙️ 自动化执行层"]
        plan[📋 Agent 行动计划]
        browser[🤖 Playwright 自动填表]
        screenshot[📝 截图和日志]
    end

    subgraph data ["💾 数据层"]
        sqlite[(💾 SQLite)]
        files[📦 上传文件/截图]
    end

    api --> ocr --> extract --> confidence --> match --> policy
    policy --> plan --> browser --> screenshot
    api --> sqlite
    intelligence --> sqlite
    automation --> sqlite
    browser --> web
    api --> files

    classDef ui fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef ai fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef data_style fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef auto fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12

    class user,web,api ui
    class ocr,extract,confidence,match,policy ai
    class plan,browser,screenshot auto
    class sqlite,files data_style
```

---

## 🧠 Agent 核心：ReAct 框架与设计思路

验收答辩时，老师不仅要看“能不能跑”，还要听清**为什么这样设计、用了哪些关键技术**。本节是整份教学文档的“技术灵魂”，建议优先掌握。

### 一句话设计哲学

> **模型决策、后端执行、规则兜底、人工把关、全程留痕。**

系统不是“把大模型接到表单上”，而是受控 Agent：DeepSeek 负责决定**下一步做什么**，后端负责**真实执行、权限拦截和审计留痕**，确定性规则负责**兜底与否决**。

### 九条核心设计思路

| # | 设计思路 | 含义 | 代码落点 |
| - | -------- | ---- | -------- |
| 1 | **决策与执行分离** | 模型只输出工具调用意图，不直接改库、不直接开浏览器 | `execute_agent_tool`（`app/main.py`） |
| 2 | **ReAct 观察-思考-行动闭环** | 每步依真实工具结果再决策，不是一次性出死计划 | `run_react_loop_stream`（`app/agent.py`） |
| 3 | **分级自主 + Human-in-the-loop** | 读取/匹配/校验全自动；提交必须人工批准 | `HIGH_IMPACT_TOOLS` + `agent-confirm` |
| 4 | **确定性护栏优先** | 校验、政策、匹配、去重不受模型影响 | `validation.py` / `policy.py` / `matching.py` |
| 5 | **证据驱动置信度** | LLM 自评 + OCR 命中 + 格式 + 算术四信号融合 | `build_field_intelligence`（`app/intelligence.py`） |
| 6 | **可观测、可追溯** | SSE 实时轨迹 + 审计事件 + Playwright 截图 | `agent-run-stream` + `audit_events` |
| 7 | **优雅降级** | 无 Key → 规则计划；无浏览器 → 模拟留痕 | `_run_agent_events` fallback |
| 8 | **职责分离** | 上传只存证据+OCR；业务理解交给 Agent | `process_document_content` vs `extract_document_content` |
| 9 | **隐私与脱敏** | 思维链不落库不上屏；错误信息净化 | `_assistant_message_with_reasoning` + `messages.py` |

更刁钻的追问应答见 [`docs/进阶验收答辩手册.md`](进阶验收答辩手册.md)。

### ReAct 循环框架（本项目 Agent 的编排范式）

**ReAct** = **Re**ason（推理）+ **Act**（行动）。区别于“让模型一次性输出完整计划再执行”，ReAct 是：

```mermaid
flowchart LR
    observe["Observe 观察\n票据+交易池+审计+上轮工具结果"] --> think["Think 思考\nDeepSeek 推理下一步"]
    think --> act["Act 行动\n调用白名单工具之一"]
    act --> observe
    think -->|"无需再调工具"| answer["Answer 结论\ngoal / risk_level / rationale"]
    act -->|"命中 submit_expense_form"| confirm["Human 人工确认\n停机等待批准"]
```

**为什么选 ReAct 而不是固定工作流？**

- 票据场景动态：有的缺字段、有的重复、有的未匹配、有的超额——固定 if-else 链无法覆盖全部组合。
- 模型能根据**真实工具返回**决定“重试 / 换工具 / 转人工”，更像 Codex、Cursor 那类 Code Agent。
- 步数有预算（`max_steps=6`），不会无限循环。

**一次 Agent 运行的典型工具链**（合规发票）：

```
extract_fields → match_transaction → policy_check → prepare_browser_submission → submit_expense_form（停机等人工确认）
```

### Agent 六大工具白名单

模型**只能**调用以下 6 个工具（`ALLOWED_AGENT_TOOLS`，`app/agent.py`）。越界工具名会被拒绝并转人工。

| 工具名 | 中文展示名 | 类型 | 作用 |
| ------ | ---------- | ---- | ---- |
| `extract_fields` | 读取并抽取字段 | 安全 | OCR 原文 → LLM/规则结构化字段 + 置信度 |
| `match_transaction` | 匹配企业卡交易 | 安全 | 商户/金额/日期加权打分，关联交易池 |
| `policy_check` | 政策校验 | 安全 | 重复/超额/模式门槛/置信度分流 |
| `request_human_review` | 转人工复核 | 安全 | 主动暂停，等待人工介入 |
| `prepare_browser_submission` | 准备浏览器提交 | 安全 | 生成提交前字段快照与行动计划 |
| `submit_expense_form` | 浏览器提交报销表单 | **高影响** | 触发 Playwright 填表；**立即停机**，等人工点“批准” |

匹配完成后，若 `reimbursement_mode_source == auto`，系统会自动判定报销模式：匹配成功 → `corporate` 企业卡核销；未匹配 → `personal` 个人垫付。

### SSE 实时执行轨迹

前端“Agent 动态”不是前端模拟动画，而是后端 **SSE（Server-Sent Events）** 逐条推送：

| 事件类型 | 含义 | 前端表现 |
| -------- | ---- | -------- |
| `thinking_started` / `thinking_done` | 模型开始/结束一轮思考 | 相位轨“思考中” |
| `tool_call_started` / `tool_call_finished` | 工具开始/完成执行 | 轨迹卡片 + 右栏制品刷新 |
| `waiting_confirmation` | 命中高影响动作 | 弹出审批窗口 |
| `fallback_to_rules` | LLM 不可用，切规则兜底 | 提示降级 |
| `done` | 本轮 Agent 运行结束 | 刷新文档/审计/自动化记录 |

实现：`run_react_loop_stream` 用 Python **生成器** yield 事件 → FastAPI `StreamingResponse` → 前端 `useSseStream` 解析。

### 重大技术与工具选型一览

| 层级 | 技术/工具 | 在本项目中的角色 |
| ---- | --------- | ---------------- |
| **Agent 智能层** | DeepSeek V4 Pro（思考模式 + Function Calling） | 多轮推理 + 原生工具调用 |
| | ReAct 循环范式 | 观察-思考-行动编排 |
| | OpenAI Python SDK | 兼容 DeepSeek API 的 `chat.completions` + `tool_calls` |
| **后端服务层** | FastAPI + Uvicorn | REST API + SSE 流式 |
| | SQLite | 票据/交易/审计/Agent 运行记录 |
| **能力工具层** | RapidOCR + pypdf | 图片/PDF 文字提取 |
| | Playwright | 真实浏览器填表 + 截图存证 |
| | difflib.SequenceMatcher | 商户名模糊匹配 |
| **前端体验层** | React 19 + Vite + TypeScript | Agent 工作台 SPA |
| | TanStack React Query | 文档/审计缓存与失效刷新 |
| | react-hook-form + zod | 结构化字段与收款信息编辑 |

答辩时可按“Agent 层 → 后端层 → 能力层 → 前端层”四层讲，每层 1–2 句话，显得结构清晰。

### 目录结构

| 路径 | 作用 | 验收时怎么说 |
| ---- | ---- | ------------ |
| `app/main.py` | FastAPI 应用入口，定义页面和 API | “这里是系统总调度中心” |
| `app/agent.py` | **ReAct Agent 闭环、工具白名单、系统提示词** | “Agent 的大脑和权限边界在这里” |
| `app/storage.py` | SQLite 表结构和数据读写 | “所有票据、交易、审计都落库” |
| `app/extraction.py` | 规则兜底抽取字段 | “没有 LLM Key 时也能跑通” |
| `app/llm.py` | OpenAI 兼容 LLM 抽取 | “支持配置真实大模型增强抽取” |
| `app/intelligence.py` | 字段置信度和处理阶段判断 | “让 AI 输出可解释、可分流” |
| `app/matching.py` | 企业卡交易匹配算法 | “用商户、日期、金额做对账” |
| `app/policy.py` | 政策 Agent 规则 | “自动拦截重复、超额和异常票据” |
| `app/automation.py` | Playwright 浏览器自动化 | “真正操作网页，不是直接写数据库” |
| `app/templates/` | 页面模板 | “验收演示看到的中文界面” |
| `tests/` | 自动化测试 | “证明系统关键链路可重复验证” |

---

## ⚙️ 端到端业务流程

### 总流程

```mermaid
flowchart TB
    accTitle: Receipt Processing Flow
    accDescr: End-to-end receipt processing flow from intake through extraction, review, matching, policy check, browser automation, and audit logging.

    intake([📥 票据进入系统]) --> ocr[🔍 上传阶段 OCR]
    ocr --> queue[📋 待 Agent 理解字段]
    queue --> trigger[👤 点击启动 Agent]
    trigger --> extract[🧠 理解并抽取字段]
    extract --> confidence{📊 置信度足够?}
    confidence -->|否| review[👤 人工复核]
    confidence -->|是| match[💰 尝试匹配企业卡交易]
    review --> match
    match --> mode{💳 报销模式?}
    mode -->|企业卡核销| policy{🛡️ 政策通过?}
    mode -->|个人垫付| payee[👤 补齐收款信息]
    payee --> policy
    policy -->|否| blocked[❌ 异常队列]
    policy -->|是| plan[📋 生成行动计划]
    plan --> browser[🤖 浏览器自动填表]
    browser --> submitted([✅ 提交成功])
    blocked --> audit[📝 审计留痕]
    submitted --> audit

    classDef start fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef process fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef decision fill:#fef9c3,stroke:#ca8a04,stroke-width:2px,color:#713f12
    classDef success fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef danger fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d

    class intake start
    class ocr,queue,trigger,extract,review,match,payee,plan,browser,audit process
    class confidence,mode,policy decision
    class submitted success
    class blocked danger
```

### 一次成功报销发生了什么

```mermaid
sequenceDiagram
    accTitle: Successful Expense Submission
    accDescr: Sequence showing how the user, API, intelligence modules, database, and Playwright browser collaborate to submit one compliant receipt.

    participant U as 👤 用户
    participant A as 🌐 FastAPI
    participant I as 🧠 智能服务
    participant D as 💾 SQLite
    participant B as 🤖 Playwright
    participant F as 📋 报销表单

    U->>A: 上传票据
    A->>I: OCR/文本提取
    I-->>A: 返回 OCR 原文
    A->>D: 保存原件、OCR 和上传审计
    U->>A: 点击“让 Agent 处理这张票据”（仅此一次）
    A->>I: 观察-思考-行动闭环：理解字段
    I-->>A: 返回字段和置信度
    A->>D: 保存字段理解结果
    A->>I: Agent 自主调用交易匹配
    I-->>A: 返回匹配交易
    A->>D: 保存匹配结果
    A->>I: Agent 判定企业卡核销或个人垫付
    I-->>A: 企业卡需流水匹配，个人垫付需收款信息
    A->>I: Agent 自主调用政策校验
    I-->>A: 返回 pass/warning/blocked
    A->>D: 保存政策结果
    A->>A: 可提交态生成提交计划并请求人工确认
    U->>A: 在审批窗口点“批准提交”
    A->>B: 启动浏览器自动化
    B->>F: 填写并提交网页表单
    F-->>B: 提交成功页
    B-->>A: 返回截图和日志
    A->>D: 保存提交记录和审计事件
    A-->>U: 展示提交结果
```

---

## 💾 数据模型

系统使用 SQLite，核心不是复杂数据库，而是完整保存“票据从进入到提交”的全过程。

```mermaid
erDiagram
    accTitle: Zhipiao Agent Data Model
    accDescr: Core data model for documents, transactions, policy results, automation runs, expense records, and audit events.

    DOCUMENTS ||--o{ POLICY_RESULTS : "has"
    DOCUMENTS ||--o{ AUDIT_EVENTS : "produces"
    DOCUMENTS ||--o{ AUTOMATION_RUNS : "runs"
    DOCUMENTS ||--o{ EXPENSE_RECORDS : "submits"
    TRANSACTIONS ||--o{ DOCUMENTS : "matched by"

    DOCUMENTS {
        string id PK "🔑 文档 ID"
        string filename "📝 文件名"
        string status "📊 处理状态"
        text ocr_text "🔍 OCR 文本"
        json fields_json "📋 结构化字段"
        json field_confidence_json "📊 字段置信度"
        string matched_transaction_id FK "🔗 匹配交易"
        string reimbursement_mode "💳 企业卡/个人垫付"
        string reimbursement_mode_source "🤖 自动/人工"
        json reimbursement_info_json "👤 收款信息"
        string policy_status "🛡️ 政策状态"
        string processing_stage "📊 处理阶段"
        string source_channel "📥 来源入口"
    }

    TRANSACTIONS {
        string id PK "🔑 交易 ID"
        string merchant "💰 商户"
        date transaction_date "⏰ 交易日期"
        float amount "💰 金额"
        string category "🗂️ 类别"
        string status "📊 匹配状态"
    }

    POLICY_RESULTS {
        string id PK "🔑 结果 ID"
        string document_id FK "🔗 票据"
        string status "🛡️ pass/warning/blocked"
        json result_json "📋 规则结果"
    }

    AUDIT_EVENTS {
        string id PK "🔑 事件 ID"
        string document_id FK "🔗 票据"
        string event_type "🏷️ 事件类型"
        string title "📝 事件标题"
        json detail_json "📋 事件详情"
    }

    AUTOMATION_RUNS {
        string id PK "🔑 执行 ID"
        string document_id FK "🔗 票据"
        boolean success "✅ 是否成功"
        text log "📝 执行日志"
        string screenshot_path "📦 截图路径"
    }

    EXPENSE_RECORDS {
        string id PK "🔑 报销记录"
        string document_id FK "🔗 票据"
        json payload_json "📋 提交字段"
    }
```

### 关键字段怎么理解

| 字段 | 所在表 | 含义 |
| ---- | ------ | ---- |
| `fields_json` | `documents` | 票据抽取出的结构化字段 |
| `field_confidence_json` | `documents` | 每个字段的可信程度 |
| `matched_transaction_id` | `documents` | 匹配到的企业卡交易 |
| `policy_status` | `documents` | 政策校验状态：`pass`、`warning`、`blocked` |
| `processing_stage` | `documents` | 当前处理阶段，比如 `auto_ready`、`needs_human_review` |
| `audit_events` | 单独表 | 记录每一步发生了什么 |

---

## 🔍 核心模块讲解

### 票据识别和字段抽取

入口分成“上传 OCR”和“Agent 字段理解”两段：

1. `process_document_content()` 保存上传文件
2. 上传阶段调用 `extract_text_from_file()` 做 OCR 或文本提取
3. 写入 OCR 原文、`ocr_completed` 审计事件和“待 Agent 理解字段”状态
4. 进入工作台后不会自动调用 Agent
5. 点击“让 Agent 处理”后，Agent 调用 `FieldExtractor.extract()` 理解并抽取结构化字段
6. 后端执行基础字段校验、重复票据检测和字段级置信度融合
7. Agent 继续编排交易匹配、政策校验、准备提交和人工确认

`app/llm.py` 的设计是“双通道”：

- 如果配置了 `LLM_API_KEY`，使用 OpenAI 兼容接口做 JSON 字段抽取
- 如果没有 Key，使用 `app/extraction.py` 中的规则兜底抽取

验收时可以这样说：

> 为了保证现场演示稳定，我做了 LLM + 规则兜底。真实部署时可以接大模型增强准确率；没有网络或 Key 时，系统仍能完成端到端流程。

### 字段级置信度

`app/intelligence.py` 负责计算字段级置信度。它会输出：

| 输出 | 含义 |
| ---- | ---- |
| `field_confidence` | 每个字段 0 到 1 的置信度 |
| `field_sources` | 字段来自 LLM、规则还是缺失 |
| `low_confidence_fields` | 需要人工复核的字段 |
| `processing_stage` | 票据应该自动处理还是人工复核 |

这个设计的意义是：AI 不是黑盒。系统不仅告诉你“识别结果是什么”，还告诉你“哪些字段不可靠”。

### 企业卡交易匹配

`app/matching.py` 用商户、金额、日期和类别做交易匹配。核心思路：

| 维度 | 权重/作用 |
| ---- | --------- |
| 商户相似度 | 判断票据商户和企业卡交易商户是否一致 |
| 金额 | 票据总金额和交易金额是否一致 |
| 日期 | 开票/消费日期和交易日期是否一致 |
| 类别 | 消费类别是否一致 |

匹配分数达到阈值后，系统把票据和交易关联起来。验收时可以说：

> 这模拟了真实费控系统里的对账能力：不是只识别票据，还要确认这张票据对应哪一笔公司支出。

### 报销模式判定

系统在交易匹配后会自动判定 `reimbursement_mode`：

| 判定结果 | 触发条件 | 提交前要求 |
| -------- | -------- | ---------- |
| `corporate` 企业卡核销 | 匹配到企业卡交易 | 必须保留匹配交易 ID，政策校验通过后才能提交 |
| `personal` 个人垫付 | 未匹配到企业卡交易，或人工切换为个人垫付 | 必须填写报销人姓名、收款账户号、开户行/渠道 |

这部分解决了一个关键业务问题：员工刷公司卡时提交票据是为了核销和对账；员工自己先付款时才需要公司后续打款。系统不把两种费用路径混在一起，而是在同一工作台里分别设置不同的校验门槛。

### 政策 Agent

`app/policy.py` 是项目里最适合讲“Agent 决策”的部分。它会综合：

- 基础字段校验结果
- 是否重复票据
- 是否超过单笔金额上限
- 是否超过类别建议阈值
- 是否匹配企业卡交易
- 当前是企业卡核销还是个人垫付
- 个人垫付时收款信息是否完整
- 关键字段置信度是否偏低

政策结果有三类：

| 状态 | 含义 | 后续动作 |
| ---- | ---- | -------- |
| `pass` | 合规，可以自动提交 | 进入自动化提交 |
| `warning` | 有提醒，需要人工确认 | 建议复核 |
| `blocked` | 违反关键规则 | 禁止自动提交 |

### 浏览器自动化

`app/automation.py` 使用 Playwright 打开 `/expense/new` 报销表单，并像人一样填写字段、点击提交、等待成功页、保存截图。

这点很重要：系统不是直接把报销记录写进数据库来假装提交，而是真的让浏览器操作网页。

验收时可以这样说：

> 方向一强调自动操作软件和工作流，所以我没有只做后台入库，而是让 Agent 使用 Playwright 操作网页表单，这体现了办公自动化能力。

### 审计留痕

`app/storage.py` 中的 `record_audit_event()` 会记录关键动作：

- `document_uploaded`
- `extraction_completed`
- `fields_updated`
- `transaction_matched`
- `policy_checked`
- `automation_planned`
- `automation_submitted`

审计时间线的价值是：当老师问“你怎么证明系统做过这些动作”，你可以打开审核页右侧给他看。

---

## 🔧 如何运行和演示

### 启动项目

在项目根目录运行：

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开浏览器：

```text
http://127.0.0.1:8000
```

健康检查：

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health
```

预期返回：

```json
{"status":"ok"}
```

### 推荐验收演示脚本

按这个顺序讲，最稳：

1. 打开首页，介绍“智能费控控制台”
2. 点击“演示数据”，必要时先“重置演示数据”，再点“生成交易池”，说明这是模拟企业卡交易数据
3. 点击“收件箱采集”，说明系统支持自动采集入口，票据以“待 Agent 理解字段”入队
4. 打开一张票据，先展示原件预览和 OCR 原文
5. 点击“让 Agent 处理这张票据”（只点一次），观察 Agent 自主推进字段理解、置信度、交易匹配、报销模式判定和政策校验
6. 如果进入提交确认窗口，说明高影响动作必须人工批准
7. 批准后展示自动提交成功页、日志、截图路径和审计时间线
8. 回到首页，展示 Agent 成功率、处理漏斗、分类支出变化

### 可用样例

| 文件 | 作用 |
| ---- | ---- |
| `samples/sample_invoice.txt` | 规范发票样例 |
| `samples/sample_receipt.txt` | 小票样例 |

---

## 🌐 API 速查

| 接口 | 方法 | 用途 |
| ---- | ---- | ---- |
| `/health` | `GET` | 健康检查 |
| `/api/documents` | `POST` | 上传单张票据（仅保存原件 + OCR，不抽取字段） |
| `/api/documents/batch` | `POST` | 批量上传票据 |
| `/api/documents/{id}` | `GET` | 查看票据详情 |
| `/api/documents/{id}` | `PATCH` | 人工修正字段 |
| `/api/documents/{id}/original` | `GET` | 内联返回原件（PDF/图片可预览） |
| `/api/documents/{id}/agent-run-stream` | `POST` | 让 Agent 处理：流式返回观察-思考-行动闭环事件 |
| `/api/documents/{id}/match` | `POST` | 人工干预：重新执行交易匹配 |
| `/api/documents/{id}/reimbursement` | `POST` | 切换企业卡核销/个人垫付模式，并保存个人垫付收款信息 |
| `/api/documents/{id}/policy-check` | `POST` | 人工干预：重新执行政策校验 |
| `/api/documents/{id}/agent-confirm` | `POST` | 人工批准高影响动作，触发浏览器提交 |
| `/api/documents/{id}/agent-reject` | `POST` | 人工驳回提交并记录原因 |
| `/api/documents/{id}/automation-runs` | `GET` | 查看浏览器执行日志与截图 |
| `/api/documents/{id}/audit` | `GET` | 查看审计时间线 |
| `/api/transactions` | `GET` | 查看企业卡交易池 |
| `/api/transactions/seed` | `POST` | 生成模拟交易 |
| `/api/intake/demo-inbox` | `POST` | 收件箱采集导入 |
| `/api/demo/reset` | `POST` | 重置演示数据（保留交易池与政策规则） |
| `/api/dashboard` | `GET` | 获取控制台指标 |

### API 之间的依赖关系

```mermaid
flowchart LR
    accTitle: API Dependency Flow
    accDescr: Recommended API call order for a full demo from transaction seeding through document processing, policy checking, and final submission.

    seed[💰 Seed transactions] --> upload[📥 Upload document]
    inbox[📥 Demo inbox] --> match[🔍 Match transaction]
    upload --> match
    match --> policy[🛡️ Policy check]
    policy --> allowed{✅ Passed?}
    allowed -->|Yes| submit[🤖 Browser submit]
    allowed -->|No| review[👤 Human review]
    submit --> dashboard[📊 Dashboard]
    review --> dashboard

    classDef process fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef decision fill:#fef9c3,stroke:#ca8a04,stroke-width:2px,color:#713f12
    classDef success fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d

    class seed,upload,inbox,match,policy,review process
    class allowed decision
    class submit,dashboard success
```

---

## ✅ 测试与质量保证

### 测试命令

```powershell
python -m pytest tests -q
```

当前后端测试收集到 76 个用例（`python -m pytest tests -q --collect-only`），另有前端组件/页面测试，主要包括：

| 测试文件 | 覆盖内容 |
| -------- | -------- |
| `tests/test_extraction.py` | 规则抽取、LLM JSON 解析 |
| `tests/test_validation.py` | 金额、日期、重复检测 |
| `tests/test_api.py` | 上传、审核页、表单提交 |
| `tests/test_automation.py` | Playwright 自动填表 |
| `tests/test_enterprise_logic.py` | 置信度、匹配、政策、仪表盘 |
| `tests/test_enterprise_api.py` | 企业级 API |
| `tests/test_enterprise_ui.py` | 控制台和审核页关键文案 |
| `tests/test_agent.py` / `tests/test_agent_api.py` | Agent 闭环、工具调用、确认/驳回、提交兜底 |
| `tests/test_pure_upload_agent_read.py` | 纯上传 + Agent 阶段 OCR/字段理解 |
| `tests/test_spa_backend.py` | SPA 静态服务与路由回退 |
| `tests/test_system_notices.py` / `tests/test_messages.py` | 系统提示分离与友好消息净化 |
| `tests/test_llm_config.py` | DeepSeek 配置加载 |
| `tests/test_realistic_fixtures.py` | 实验数据包一致性 |

前端测试（`frontend`，`npm run test`）覆盖工作台、命令栏、相位轨、审批卡、人工复核卡、Lightbox、SSE 流等组件。

### 为什么测试很重要

验收时如果老师质疑“系统只是能跑一次”，你可以说：

> 我写了自动化测试覆盖核心业务路径，包括票据识别、字段校验、交易匹配、政策拦截、浏览器自动填表和 UI 展示。这样可以证明系统不是偶然跑通，而是关键功能可重复验证。

---

## 💬 答辩问答准备

### 1. 这个项目为什么叫 Agent？

因为它不是单纯的 OCR 工具，而是会连续完成多个任务：基于 OCR 原文理解字段、判断置信度、匹配交易、执行政策校验、生成行动计划、调用浏览器工具完成表单提交。这种“感知输入、做出判断、调用工具、完成任务”的流程符合 Agent 应用形态。

### 2. 和普通票据识别系统有什么区别？

普通系统通常只识别字段。本项目多了企业报销工作流：字段置信度、人机协同、企业卡交易匹配、政策 Agent、浏览器自动填表、审计留痕和控制台指标。

### 3. 如果没有 LLM Key，系统还能跑吗？

能。系统有规则兜底抽取逻辑，没有 Key 时仍能完成上传 OCR、字段理解、审核、交易匹配、政策校验和自动填表。配置 Key 后可以增强字段理解和抽取效果。

### 4. 政策 Agent 是怎么判断的？

它综合基础校验、重复票据、金额上限、类别阈值、交易匹配和字段置信度。结果分为 `pass`、`warning`、`blocked`。如果是 `blocked`，系统会阻止自动提交。

### 5. 为什么要做字段置信度？

因为 AI 结果不能盲信。字段置信度用于告诉用户哪些字段可靠、哪些字段需要人工复核。这样系统更接近真实企业软件中的人机协同流程。

### 6. 为什么要用 Playwright？

课程方向一要求自动操作软件与工作流。Playwright 可以控制浏览器打开网页、填写表单、点击提交并保存截图，能直观展示 Agent 调用工具完成办公任务。

### 7. 为什么不直接接真实邮箱或企业卡？

本项目是课程验收场景。为了保证现场稳定，不依赖真实账号和外部网络，使用模拟邮件收件箱和模拟企业卡交易池。但系统接口和流程按真实产品形态设计，后续可以替换为真实 Gmail、Outlook、飞书或企业卡 API。

### 8. 企业卡交易池是员工刷的卡吗？

是。可以理解为公司给员工发的 corporate card 或虚拟企业卡流水。员工刷企业卡后仍要提交发票，因为公司需要证明这笔支出真实、合规、可入账。这条路径更准确地说是“企业卡核销/对账”，不是公司再给员工打钱。

### 9. 产品如何支持个人垫付后的报销？

如果票据没有匹配到企业卡流水，或经办人手动切换为“个人垫付”，系统会要求填写报销人姓名、收款账户号、开户行/渠道。政策校验通过后，Agent 继续进入提交确认；这时表单里带上收款信息，表示公司后续要把钱打给员工。

### 10. 数据存在哪里？

结构化数据存在 SQLite 数据库 `data/app.db`，上传文件在 `data/uploads`，自动化截图在 `data/screenshots`。

### 11. 系统如何处理异常票据？

字段缺失、金额不一致、重复票据、超额票据、企业卡核销未匹配交易、个人垫付缺少收款信息、低置信度字段都会被标记。严重问题会进入 `blocked`，不能自动提交；一般问题进入人工复核。

### 12. 这个项目有什么可扩展方向？

可以扩展真实邮件接入、真实企业卡 API、飞书/钉钉审批、更多票据类型、多用户权限、管理后台、模型评测集和准确率报告。

---

## 🔧 常见问题排查

### 页面打不开

先确认服务是否启动：

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health
```

如果没有返回 `{"status":"ok"}`，重新启动：

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Playwright 自动填表失败

常见原因是浏览器依赖没有安装。执行：

```powershell
python -m playwright install chromium
```

然后重新启动服务。

### 图片 OCR 识别不到

确认安装依赖：

```powershell
python -m pip install rapidocr_onnxruntime
```

如果现场网络不稳定，可以优先使用 `samples/` 中的文本样例演示，保证端到端流程稳定。

### 票据被政策拦截不能提交

这是设计行为。你可以打开审核页查看“政策 Agent”区域，通常原因是重复票据、金额超限或字段异常。修正字段后重新执行政策校验。

---

## 📌 验收前 10 分钟速记

如果只剩很短时间，记住这 6 句话：

1. 本项目是方向一的办公自动化 Agent，解决报销票据处理问题
2. 核心流程是上传 OCR、Agent 字段理解、置信度复核、交易匹配、政策校验、自动填表
3. AI 体现在 OCR/LLM 抽取、字段置信度、政策 Agent 决策和工具调用
4. 自动化体现在 Playwright 像人一样操作网页表单
5. 大厂级体现在控制台、处理漏斗、交易匹配、政策拦截、审计留痕
6. 系统有自动化测试，关键链路可重复验证

---

## 🔗 参考资料

- FastAPI documentation. https://fastapi.tiangolo.com/
- Playwright for Python documentation. https://playwright.dev/python/
- SQLite documentation. https://www.sqlite.org/docs.html
- Mermaid documentation. https://mermaid.js.org/
