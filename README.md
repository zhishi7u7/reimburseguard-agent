# ReimburseGuard 智票风控 Agent

> 让企业报销更可控：政策可配置、风险可拦截、效果可度量。

ReimburseGuard 是面向中小企业财务与员工的报销风控工作台。它把票据处理主闭环——**上传 → OCR → 字段抽取 → 交易匹配 → 政策/风控 → 人工复核 → 确认 → 浏览器提交 → 审计留痕**——建在一个可版本化的规则引擎、可解释的 0–100 风险评分和可离线复现的评测台上。后端使用 FastAPI + SQLite，前端为 React SPA（Vite 预构建至 `app/static/spa`），OCR 使用 RapidOCR，LLM 兼容 DeepSeek/OpenAI 接口并在无 Key 时确定性规则兜底。

## 项目截图

| 处理台：统一工作台与票据队列 | 政策中心：版本化规则库 |
| --- | --- |
| ![处理台](docs/assets/screenshots/01_dashboard.png) | ![政策中心](docs/assets/screenshots/02_policy_center.png) |
| **政策试算：选票复算、返回命中条款** | **复核页风控面板：风险分环、evidence、改值 diff** |
| ![政策试算](docs/assets/screenshots/02b_policy_simulator.png) | ![风控面板](docs/assets/screenshots/03_risk_panel.png) |
| **看板：风险分布与拦截统计** | **离线评测报告：传统方案 vs ReimburseGuard** |
| ![看板风险统计](docs/assets/screenshots/05_dashboard_risk.png) | ![评测报告](docs/assets/screenshots/04_eval_report.png) |
| **政策文档草稿 + 版本对比批量重放** | **异步任务中心：批量上传与批量 Agent** |
| ![政策增强](docs/assets/screenshots/07_policy_replay.png) | ![任务中心](docs/assets/screenshots/08_task_center.png) |
| **报销前预检：员工自助检查** | **复核协同、申诉、原件溯源与发票查验** |
| ![报销预检](docs/assets/screenshots/09_precheck.png) | ![复核协同](docs/assets/screenshots/12_review_workflow.png) |

更多截图见 [docs/assets/screenshots](docs/assets/screenshots/)，可视化评测报告见 [docs/eval_report.html](docs/eval_report.html)。

## 核心能力

- **政策即代码（Policy-as-Code）**：默认制度存 `policies/default_policy.yaml`，加载进 SQLite 的 `policies`、`policy_rules` 表；支持 draft / active / archived 版本切换、规则增删改、启停与优先级。规则类型包括 `amount_limit`（按次/晚/天/人/人天，支持 category、city_tier、grade 作用域）、`category_threshold`、`require_approval_over`、`submission_window_days`、`duplicate_policy`、`allowed_categories`、`risk_threshold`。
- **可解释求值引擎**：按 priority 求值；同一条件命中多条时，作用域更具体的规则优先。返回 `status`、`blockers`、`warnings`、`explanations`、`required_approvals` 与 `matched_rules`（含 `rule_id`、`rule_key`、`effect`、`detail`、`clause_ref`、`priority`）。每次评估写入 `policy_evaluations`，审计事件中包含 `policy_id`、`policy_version` 与命中条款。
- **风控层（Risk Layer）**：发票号 NFKC 规范化（去空格、全角转半角）后**跨员工全历史查重**；规范化销售方 + 开票日期 ±1 天 + 金额的指纹查重；文件 SHA-256 查重；同销售方/同购买方 3 天内合计超过类别上限的拆票识别；购买方名称/税号与公司档案一致性校验；未来开票日期、非正金额、异常币种拦截；人工改值快照与 diff（金额调高与身份字段篡改记 high）。所有检查返回结构化 `evidence`，风险分按权重汇总到 0–100，默认风险阈值 70 由政策配置。
- **人工复核与可控自动化**：风险命中、低置信度或政策拦截会阻止自动提交；复核页展示风险分环、命中检查项、当前值/对比值/期望值/原件 id、人工改值前后 diff。合规票据仍需人工确认后才由 Playwright 填写并提交报销表单；`RUN_AUTOMATION=0` 时记录模拟提交留痕。
- **评测台（Eval Harness）**：`eval/cases/` 含 30 条程序生成的合成用例（正常 8、超限 5、重复 5、拆票 3、低置信度/缺件 4、人工改值/篡改 3、政策例外 2），图片均由 `eval/generate_cases.py` 生成，无任何真实票据。`rule` 模式完全离线，输出 JSON 与 Markdown 报告；`llm` 模式调用 DeepSeek 并已完成真实 API 实测（30/30，见下文）。
- **安全与合规设计**：密钥只来自环境变量或本机 `.env.local`（已 gitignore），不写入仓库、日志或截图；不落库模型 reasoning 原文；保留根目录 `LICENSE` 与完整版权声明。
- **政策文档与版本治理（v2）**：上传 md / txt / pdf / yaml 政策文档，LLM 或规则解析生成可执行政策草稿（不自动激活）；支持两个政策版本的规则 diff，并在 30 条合成用例或当前票据库上批量重放，展示决策迁移和受影响样本。
- **异步任务与复核协同（v2）**：批量上传进入后台任务队列（进度、失败项、取消、重试），支持批量 Agent 处理；通知中心统一提醒风险/复核/任务/申诉；角色切换（员工 / 财务复核 / 财务管理员）+ 认领、指派、补件、复核通过、例外通过、退回与员工申诉闭环。
- **易用性与溯源（v2）**：复核页支持 OCR 原文片段高亮定位字段；发票查验（默认 mock，可接外部 HTTP）；看板支持风险/复核/日期筛选及 CSV/Excel、审计 CSV 导出；独立审计日志检索页与员工报销前预检页。
- **财务与风控增强（v2）**：外币按配置汇率快照折算为本位币参与政策/预算判断；项目、成本中心、部门、员工四级月度预算；供应商黑/关注名单；同商户跨员工团队集中报销异常；发票查验失败阻断提交。
- **视觉与交互（StyleKit Liquid Glass）**：采用暖纸面画布 `#F3F2ED` + 稳定实色信息卡 `#FCFCFA`，悬浮导航胶囊、通知菜单和玻璃控件使用定向 1px 高光、SVG 位移折射（Chromium 启用、其他浏览器自动降级为磨砂）与 110ms 按压 / 420ms 弹簧回弹；支持键盘焦点环、减少动态效果和减少透明度偏好。

## 架构

```mermaid
flowchart LR
    subgraph UI["React SPA (Vite 预构建)"]
        D[处理台 / 上传]
        PC[政策中心 / 试算]
        RV[复核页 / 风控面板]
        DB[风险分布看板]
    end

    subgraph API["FastAPI 应用层"]
        DOC["/api/documents/*"]
        POL["/api/policies/*"]
        DASH["/api/dashboard"]
    end

    subgraph PIPE["票据处理管线"]
        OCR["RapidOCR / pypdf / 文本"] --> EX["字段抽取（LLM 或规则兜底）"]
        EX --> MATCH["企业卡交易匹配"]
        MATCH --> RISK["Risk Layer\n查重 / 拆票 / 抬头 / 合法性 / 改值"]
        RISK --> POLENG["Policy Engine\nYAML/SQLite 规则求值"]
        POLENG --> AUDIT["审计 + policy_evaluations"]
    end

    subgraph DATA["SQLite + 文件"]
        DBF[("documents / policies\npolicy_rules / audit_events")]
        PROF["config/company_profile.yaml"]
        DEF["policies/default_policy.yaml"]
    end

    subgraph SUBMIT["提交与评测"]
        AG["受控 Agent 循环\n白名单工具 / 人工确认"] --> PW["Playwright 填表截图"]
        EV["eval.run\n30 条合成用例"] --> RPT["report.json / report.md\nreference_report.*"]
    end

    D --> DOC
    PC --> POL
    RV --> DOC
    DB --> DASH
    DOC --> OCR
    POL --> POLENG
    DASH --> DBF
    POLENG --> DBF
    RISK --> PROF
    POLENG --> DEF
    RISK --> AG
    POLENG --> AG
    AG --> PW
    EV --> DOC
```

主闭环采用受控 Agent 交互：上传阶段只做 OCR 入队；点击「让 Agent 处理」后完成字段理解、匹配、风险与政策评估；只有无阻断项、风险分未越阈值且满足报销模式条件的票据才会进入提交确认。DeepSeek 不可用或未配置 Key 时，系统走确定性规则计划并保留同样的风控与审计。

## 快速开始

### 环境要求

- Python **3.11 或 3.12**（已验证 Python 3.12.13；当前 `rapidocr_onnxruntime 1.4.4` 在 Python 3.13 上无可用发行版，见 [docs/benchmark-methodology.md](docs/benchmark-methodology.md)）
- Node.js 20+ 与 npm（仅前端开发/重建需要；仓库已包含预构建 SPA）
- 无需 API Key 即可运行规则兜底和离线评测

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env.local   # 可选：填入 LLM_API_KEY 等，禁止提交 .env.local
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000`。FastAPI 直接服务 `app/static/spa` 中已构建的 React SPA：`/` 处理台、`/policies` 政策中心、`/tasks` 异步任务中心、`/precheck` 报销预检、`/audit` 审计日志、`/documents/{id}` 复核/工作台，`/expense/new` 仍是 Playwright 填写并提交的报销表单。

容器化启动（可选）：

```bash
docker compose up --build
python scripts/backup_db.py --db data/app.db
```

Windows PowerShell 设置环境变量示例：

```powershell
$env:LLM_API_KEY=""
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_MODEL="deepseek-v4-pro"
$env:LLM_THINKING="enabled"
$env:LLM_REASONING_EFFORT="max"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> 早期 7 张演示票据的日期集中在 2026 年 6–7 月。按默认 60 天提交时限，在 2026 年底重放时会触发逾期提醒；如需原样回放历史演示，可在启动前设置 `APP_TODAY=2026-07-10`（仅影响业务日期判断，不影响系统时间）。日常使用请留空，按真实日期评估。

### 使用演示数据

- 处理台「演示数据」：生成交易池、导入收件箱、重置演示数据。
- 复现截图中的 30 条合成数据（仅本地 `data/`，脚本不提交任何真实票据）：

```bash
python scripts/prepare_showcase.py
APP_DATABASE_PATH=data/showcase.db APP_UPLOAD_DIR=data/showcase_uploads \
APP_SCREENSHOT_DIR=data/showcase_screenshots APP_TODAY=2026-12-20 RUN_AUTOMATION=0 \
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 政策与配置

- 默认政策：[policies/default_policy.yaml](policies/default_policy.yaml)
- 公司抬头与查重配置：[config/company_profile.yaml](config/company_profile.yaml)，也可用 `COMPANY_PROFILE_PATH` 指向自定义 YAML。默认档案含两个演示主体（当前公司与历史演示抬头），生产部署请只保留真实主体。
- 汇率快照：[config/exchange_rates.yaml](config/exchange_rates.yaml)（`EXCHANGE_RATES_PATH` 可覆盖），默认支持 CNY/RMB/USD/EUR/HKD/JPY 折算。
- 预算：[config/budgets.yaml](config/budgets.yaml)（`BUDGETS_PATH` 可覆盖），按 project > cost_center > department > employee > 员工默认上限匹配。
- 供应商名单：[config/suppliers.yaml](config/suppliers.yaml)（`SUPPLIERS_PATH` 可覆盖），支持黑名单/关注名单/白名单。
- 可选环境变量：`NOTIFY_WEBHOOK_URL`（风险/任务/申诉 Webhook 通知）、`INVOICE_VERIFY_PROVIDER=mock|http`、`INVOICE_VERIFY_ENDPOINT`、`INVOICE_VERIFY_TOKEN`。
- `app/policy.py` 的 `evaluate_policy(...)` 提供兼容入口，内部委托到规则引擎与 YAML 默认政策；现有调用方与测试无需修改。

默认规则示例：

| rule_key | 类型 | 作用域/条件 | 效果 | 条款 |
| --- | --- | --- | --- | --- |
| `duplicate_expense` | `duplicate_policy` | 命中重复/指纹/文件 SHA | block | 第 7.1 条 |
| `single_amount_limit` | `amount_limit` | 单笔 `> 2000` | block | 第 3.2 条 |
| `lodging_first_tier_p5_p6` | `amount_limit` | `差旅住宿`、`city_tier=1`、`P5/P6`、`600 元/晚` | block | 第 4.1 条 |
| `meal_category_threshold` | `category_threshold` | `餐饮 > 300` | warn | 第 5.3 条 |
| `total_approval_over_5000` | `require_approval_over` | 报销总额 `> 5000` | require_approval | 第 3.5 条 |
| `submission_window_60_days` | `submission_window_days` | 费用发生后 `> 60 天` | warn | 第 6.1 条 |
| `allowed_expense_categories` | `allowed_categories` | 不在允许类别目录 | block | 第 2.1 条 |
| `high_risk_threshold` | `risk_threshold` | 风险分 `>= 70` | block | 第 8.1 条 |

### 政策 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/policies` | 列出政策版本及规则 |
| POST | `/api/policies` | 新建草稿（不会自动激活） |
| PUT | `/api/policies/{id}` | 修改草稿/生效版本元数据 |
| POST | `/api/policies/{id}/rules` | 新增规则 |
| PUT / DELETE | `/api/policies/{id}/rules/{rule_id}` | 编辑 / 删除规则 |
| POST | `/api/policies/{id}/activate` | 激活版本，其他 active 版本自动归档 |
| POST | `/api/policies/{id}/archive` | 归档非生效版本 |
| POST | `/api/policies/simulate` | 传入 `fields` + `context`，返回命中规则与条款，不落库、不写审计 |

试算请求示例：

```bash
curl -s http://127.0.0.1:8000/api/policies/simulate \
  -H 'Content-Type: application/json' \
  -d '{
    "fields": {"document_type":"发票","seller_name":"杭城悦庭酒店管理有限公司","issue_date":"2026-12-09","total_amount":900,"category":"差旅住宿"},
    "context": {"evaluation_date":"2026-12-20","grade":"P6","city_tier":1,"nights":1}
  }'
```

返回中的 `matched_rules` 会包含 `lodging_first_tier_p5_p6`、`effect: "block"`、`detail` 和 `clause_ref: "第 4.1 条 一线城市住宿标准 600 元/晚"`。

## 风控检查项与评分

| 检查 key | 触发条件 | 权重/分 | 默认行为 |
| --- | --- | ---: | --- |
| `legal_issue_date` | 开票日期晚于评估日期 | 60 | 拦截 |
| `legal_amount` | 金额缺失或 ≤ 0 | 65 | 拦截 |
| `legal_currency` | 币种不在公司档案允许范围 | 45 | 拦截 |
| `duplicate_invoice_number` | 规范化发票号与任一历史单据相同（跨员工） | 85 | 拦截 |
| `duplicate_file_sha256` | 文件 SHA-256 相同 | 80 | 拦截 |
| `duplicate_fingerprint` | 销售方规范化后一致、日期 ±1 天、金额相同 | 75 | 拦截 |
| `split_invoice_suspected` | 同销售方/同购买方 3 天内、去重后单据数 ≥ 2 且合计超过类别上限 | 65 | 拦截 |
| `buyer_mismatch` | 购买方名称/税号不在公司档案 | 45（block）/ 20（warn） | 由 `company_profile.yaml` 配置 |
| `human_edit_amount_raised` | 相对 AI 抽取快照调高总金额 | 75 | 高风险，叠加政策 `risk_threshold` 拦截 |
| `human_edit_identity_modified` | 人工修改发票号/日期/销售方等身份字段 | 70 | 高风险，叠加 `risk_threshold` 拦截 |
| `low_confidence_or_missing_fields` | 关键字段低置信、缺失或发票缺明细 | 最高 30 | 转人工复核 |

风险分为各触发项分数之和并截断到 100。默认政策要求 ≥70 分必须人工复核；可在政策中心修改 `high_risk_threshold` 的条件或效果。每个检查项的 `evidence` 包含命中的字段、当前值、对比值/期望值、规则键及（若适用）历史原件 id。

## 评测台

```bash
python -m eval.run --mode rule                    # 离线运行 ReimburseGuard 规则链 → eval/report.*
python -m eval.run --mode rule --engine reference  # 同一数据集运行传统方案对照 → eval/reference_report.*
python -m eval.run --mode llm --out-dir eval/llm_report  # 需配置 LLM_API_KEY；真实 LLM 实测
python -m eval.generate_cases                     # 重新生成 30 条合成用例与票据
python scripts/render_eval_report.py              # 将 JSON 报告渲染为 docs/eval_report.html
```

- 用例目录：[eval/cases](eval/cases)，每张票据为程序生成的 PNG，上下文只含合成历史单据与交易。
- 产出：[eval/report.json](eval/report.json)、[eval/report.md](eval/report.md)、[eval/reference_report.json](eval/reference_report.json)、[eval/reference_report.md](eval/reference_report.md)、[eval/llm_report/report.md](eval/llm_report/report.md)、[eval/llm_report/report.json](eval/llm_report/report.json)。
- 指标定义：
  - **端到端一次通过率**：预期决策一致 + 目标字段全部抽取正确 + 人工改值留痕符合预期。
  - **违规拦截召回率**：预期 `blocked` 的用例实际进入 `blocked` 的比例。
  - **风险转人工召回率**：预期 `blocked` 或 `review` 的用例没有被直接放行的比例。
  - **误报率**：预期 `pass` 的合规用例被拦截或转人工的比例。
  - **平均人工介入次数**：放行/复核各计 1 次确认，拦截记 0 次提交。
  - **字段抽取准确率**：逐字段微平均；人工改值/篡改用例以 AI 抽取快照为基准。
  - **Token 成本**：rule 模式固定为 0；llm 模式按 token 用量与环境变量 `EVAL_PRICE_INPUT_PER_M`、`EVAL_PRICE_OUTPUT_PER_M` 折算（未配置价格时为 0）。

### 传统方案 vs ReimburseGuard（真实运行数据）

以下数字直接来自 `eval/report.json` 与 `eval/reference_report.json`，均为 `rule` 模式、同一 30 条合成用例、同一 OCR 与字段抽取器，仅替换政策/风控决策路径：

| 指标 | 传统方案（硬编码政策/简单查重） | ReimburseGuard | 变化 |
| --- | ---: | ---: | --- |
| 端到端一次通过率 | 63.3% (19/30) | **100.0% (30/30)** | +36.7pp |
| 字段抽取准确率 | 100.0% (390/390) | 100.0% (390/390) | 持平 |
| 违规拦截召回率 | 41.2% (7/17) | **100.0% (17/17)** | +58.8pp |
| 风险转人工召回率 | 50.0% (10/20) | **100.0% (20/20)** | +50.0pp |
| 误报率 | 0.0% (0/10) | 0.0% (0/10) | 持平 |
| 平均人工介入次数 | 0.77 次/用例 | **0.43 次/用例** | 减少误放行后的确认 |
| 平均耗时 | 776.5 ms/用例 | 832.6 ms/用例 | 风控检查增加约 56 ms |
| Token 用量 / 成本 | 0 / ¥0.000000 | 0 / ¥0.000000 | rule 离线 |

> 上表是 30 条合成用例、规则模式下的结果，不代表生产环境或所有真实票据的准确率；真实 LLM 模式结果单列如下，不与离线 rule 指标混报。

传统方案的 15 个失败用例主要集中在：未规范化/指纹重复、拆票、一线城市住宿分级、总额审批、低置信度与缺件，以及人工改值篡改；具体逐条原因见报告明细表。

### 真实 LLM 模式实测（补充）

使用当前配置对同一份 30 条合成集完整运行 `python -m eval.run --mode llm --out-dir eval/llm_report`：`deepseek-v4-pro`、`LLM_THINKING=disabled`、`LLM_MAX_TOKENS=2000`。报告见 [eval/llm_report/report.md](eval/llm_report/report.md) 与 [eval/llm_report/report.json](eval/llm_report/report.json)。

| 指标 | 真实 LLM 模式（thinking=disabled） |
| --- | ---: |
| 端到端一次通过率 | **100.0% (30/30)** |
| 字段抽取准确率 | **100.0% (390/390)** |
| 违规拦截召回率 | **100.0% (17/17)** |
| 风险转人工召回率 | **100.0% (20/20)** |
| 误报率 | **0.0% (0/10)** |
| 平均人工介入次数 | 0.43 次/用例 |
| 平均耗时 | 28.03 秒/用例 |
| Token 用量 | 724,806（prompt 693,719 / completion 31,087） |
| Token 成本 | 未配置单价，报告按 0 计（不代表实际免费） |

LLM 模式实测前修复了三个稳定性问题：票据类型统一归一为“发票/小票/收据”，避免详细票种绕过缺发票号校验；`thinking=disabled` 时固定低温度 `0.1`；LLM 返回空明细时不覆盖规则兜底已抽取的 `line_items`，并清理与发票号码重复的发票代码。该结果仍是 30 条合成用例、单次模型配置下的实测，LLM 输出具有随机性，生产需保留规则兜底与人工确认。

> 说明：`llm` 模式无 Key 时返回退出码 2、不写伪造报告；本仓库已提交的 LLM 报告是配置 Key 后的真实运行结果。`thinking=enabled + reasoning_effort=max` 的全量评测耗时明显更长，本次未跑全量。

## 测试

```bash
python -m pytest tests -q
cd frontend && npm install && npm test -- --run && npm run build
```

仓库附带的 [.github/workflows/ci.yml](.github/workflows/ci.yml) 会在 push/PR 时跑后端测试、前端测试与构建，并执行 `python -m eval.run --mode rule` 与参考方案对照评测（均不依赖 API Key）。

本次修复后实测：

- 后端：**123 passed**（包含既有回归测试、4 项 LLM 抽取/校验回归测试，以及 6 项 v2 功能测试：政策草稿与重放、任务中心、复核角色/申诉、溯源/预检/导出、多币种/预算/供应商/团队异常/发票查验；`tests/conftest.py` 为固定日期演示样例冻结 `APP_TODAY=2026-07-10`，新测试使用显式 `evaluation_date`）
- 前端：**70 passed**（23 个测试文件，含政策中心、风控面板、任务中心、报销预检、处理台与看板测试）
- 前端生产构建：`tsc -b && vite build` 成功，产物已更新至 `app/static/spa`
- 评测：`rule`、`reference` 离线跑完 30 条；真实 `llm` 模式跑完 30 条并生成 [eval/llm_report](eval/llm_report) 报告
- 增强功能：后端新增 6 组接口/逻辑测试，前端新增任务中心与报销预检页面测试；Docker Compose 与 SQLite 在线备份脚本已提供

## 目录结构

```text
app/
  policy_engine.py      # 政策库、YAML 装载、规则求值与 PolicyStore
  policy_service.py     # 风险 + 政策 + 旧兼容检查的组合服务
  risk.py               # 查重、指纹、拆票、抬头、合法性、改值 diff、风险分
  policy.py             # evaluate_policy 兼容适配层与例外处理
  llm.py                # DeepSeek 字段抽取、票据类型/发票代码清理与用量统计
  agent.py              # ReAct 循环、工具白名单、提交前人工确认
  policy_draft.py       # 政策文档解析草稿、版本 diff、批量重放
  finance.py            # 汇率折算、预算、供应商名单、发票查验
  operations.py         # 筛选导出、OCR 片段溯源、预检、趋势统计
  task_center.py        # 后台任务队列执行器与通知/Webhook
  main.py               # FastAPI 路由、上传/审核/政策/评测用上下文 API
  storage.py            # SQLite 幂等迁移与文档/交易/审计存储
  dashboard.py          # 看板统计（含风险分布与拦截统计）
  static/spa/           # 预构建 React SPA
config/company_profile.yaml
config/exchange_rates.yaml
config/budgets.yaml
config/suppliers.yaml
policies/default_policy.yaml
docs/sample_policy.md  # 政策文档转草稿演示文件
frontend/src/
  pages/PolicyCenter.tsx, TaskCenter.tsx, Precheck.tsx, AuditCenter.tsx
  components/RiskPanel.tsx
  components/PolicyDraftPanel.tsx, PolicyReplayPanel.tsx, ReviewTools.tsx, TopbarTools.tsx
  pages/Dashboard.tsx, Review.tsx
eval/
  cases/                # 30 条合成用例 + receipts/*.png
  generate_cases.py
  reference_engine.py
  run.py
  report.md/json, reference_report.md/json
  llm_report/report.md/json  # 真实 LLM 模式实测报告
docs/
  demo.md               # 3 分钟演示脚本
  eval_report.html      # 可视化评测报告
  benchmark-methodology.md  # 环境说明与评测方法
  assets/screenshots/   # README 使用的真实运行截图
scripts/
  prepare_showcase.py, capture_screenshots.py, render_eval_report.py, backup_db.py
tests/
```

## 已知限制与后续扩展

- 角色切换通过请求头 `X-Actor-Role` / `X-Actor-Name` 模拟员工、财务复核与管理员，用于本地演示权限边界；不含真实登录/SSO、生产级 RBAC、多租户隔离、真实 ERP/财务系统对接和真实支付。
- 外币折算使用本地配置的汇率快照；生产应接财务汇率表或每日定时更新。默认预算/供应商名单是演示配置，可在 `config/` 中替换。
- 发票查验默认使用本地 mock 查验器（按票号规则返回 verified/void/red_flush/invalid）；外部查验需实现 `INVOICE_VERIFY_PROVIDER=http` 对应 HTTP 接口。Webhook 通知仅做尽力投递，未做重试队列。
- 评测集是 30 条合成用例，覆盖必做场景但规模有限；后续可扩展到数千条真实脱敏样本、对抗样本与跨制度回归集。
- `llm` 模式已接通字段抽取与 Agent 用量统计并完成真实实测（`thinking=disabled`，30/30）；`thinking=enabled + reasoning_effort=max` 的全量评测未跑。LLM 调用有网络延迟与随机性（本次约 28 秒/用例），生产应保留规则兜底、人工确认，并可在 CI 之外定时做 LLM 对照回归。
- 拆票识别是确定性的 3 天窗口 + 同销售方/同购买方 + 类别上限启发式；生产可按商户/员工/项目维度配置窗口与上限。
- 政策文档转草稿已完成：md/txt/pdf/yaml 均可解析为草稿，LLM 不可用时自动退化到规则解析；草稿始终需人工确认后保存和激活。复杂排版文档的条款切分仍建议人工校对。
- PDF 表格明细抽取基于文本行启发式；复杂排版/扫描 PDF 建议配合 OCR 或人工复核。

## 许可

本项目采用 MIT 许可证，完整许可与版权声明见 [LICENSE](LICENSE)。使用、修改或分发时请保留该声明。
