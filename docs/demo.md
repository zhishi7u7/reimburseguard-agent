# ReimburseGuard 3 分钟演示脚本

> 目标：用一条主线讲清楚「政策可配置、风险可拦截、效果可度量」。全程只使用合成票据与本地演示数据库，不出现真实密钥或真实票据。

## 演示前准备（不占 3 分钟）

```bash
python scripts/prepare_showcase.py
APP_DATABASE_PATH=data/showcase.db APP_UPLOAD_DIR=data/showcase_uploads \
APP_SCREENSHOT_DIR=data/showcase_screenshots APP_TODAY=2026-12-20 RUN_AUTOMATION=0 \
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000`。`data/showcase.db` 内有 30 张由 `eval/generate_cases.py` 生成的合成票据，其中：

- 通过：`normal_01.png` ~ `normal_08.png`、`exception_01.png`、`exception_02.png`
- 拦截/复核：`over_*.png`、`dup_*.png`、`split_*.png`、`low_*.png`、`tamper_*.png`
- 个人垫付与政策上下文已按用例预置好，可直接打开复核页演示。

如果想验证真实 Playwright 提交：另开一个使用默认 `RUN_AUTOMATION=1` 的服务或在演示前上传一张合规票据并等到「待确认」，批准提交后会打开 `/expense/new`、填写并提交，保存日志与截图到 `data/screenshots/`。

---

## 0:00–0:25 处理台：先看全局与风险分布

1. 打开 `/`，展示顶部品牌 **ReimburseGuard 智票风控 Agent**、上传区与「票据队列」（30 张合成票据）。
2. 指出列表中的政策状态（通过 / 拦截）与「打开工作台」入口；说明上传后先做 OCR，由 Agent 接管字段理解与评估。
3. 点击右上「查看更多数据」，滚动到指标卡与「风险分布 / 拦截统计」：
   - 5 个指标：总票据、Agent 成功率、异常票据、风险拦截、节省时间。
   - 风险分布条：低 / 中 / 高风险数量。
   - 拦截统计：`split_invoice_suspected`、`duplicate_fingerprint`、`human_edit_*` 等命中次数。
4. 一句话：**看板不再只报处理量，而是同时回答“风险在哪里、拦了多少”。**

## 0:25–1:05 政策中心：政策即代码，改规则立即可试算

1. 点击顶部导航「政策中心」。
2. 左侧展示政策版本（默认 v1.0.0 生效中）；主区展示 10 条规则，强调每条规则都有 `rule_key`、`type`、`effect`、`priority`、`scope`、`condition` 和 `clause_ref`：
   - `single_amount_limit`：单笔 >2000 拦截，第 3.2 条。
   - `lodging_first_tier_p5_p6`：一线城市 P5/P6 住宿 600 元/晚，第 4.1 条。
   - `meal_category_threshold`：餐饮 >300 提醒，第 5.3 条。
   - `total_approval_over_5000`：总额 >5000 需专项审批，第 3.5 条。
   - `submission_window_60_days`：超过 60 天提醒，第 6.1 条。
   - `high_risk_threshold`：风险分 ≥70 必须人工复核，第 8.1 条。
3. 点击「复制为新版本」：演示新版本以草稿创建、不会自动激活；版本切换可用「激活此版本」，归档不影响当前生效版本。
4. 在「政策试算」面板选择票据 `over_02.png`（一线城市 P6 住宿 900 元），直接点击「开始试算」：
   - 右侧立即返回：政策 v1.0.0、`blocked`、风险分 0、命中 1 条规则。
   - 命中规则 `lodging_first_tier_p5_p6`，effect=block，detail=“一线城市 P5-P6 住宿超过 600.00 元/晚（实际 900.00 元/晚）”，条款 `第 4.1 条 一线城市住宿标准 600 元/晚`。
   - 提示 toast：“试算完成，未写入数据库”。
5. （可选口头补充）把字段 JSON 的 `total_amount` 改成 500 再点试算，命中规则立即消失，证明 simulate 是实时求值而非静态展示。若要先演示改规则：复制 v1.0.1 草稿 → 编辑 `meal_category_threshold` 条件为 `{"threshold": 200}` → 保存 → 选 `normal_02.png`（餐饮 256 元）用草稿试算，命中提醒；激活前不影响线上评估。

## 1:05–1:50 风险拦截：复核页的风控面板

1. 返回处理台，搜索 `1809` 或找到「上海智造科技有限公司 · 1809.00」的票据（`tamper_01.png`），点击「打开工作台」。
2. 指出页面已阻止自动提交，左侧是人工复核卡片；滚动右侧到 **「风控面板」**：
   - 风险分环形图 **75/100 高风险**，阈值 ≥70 必须人工复核，命中 2 项检查。
   - 检查项 `human_edit_amount_raised`（+75 分）：人工将总金额从 109.0 调高到 1809.0。
   - evidence 行显示 `total_amount`：当前 1809，对比 109，期望“与 AI 抽取快照一致”，规则键 `human_edit_amount_raised`。
   - 人工改值 diff 区域用红色高亮「总金额：109 → 1809，高风险改值 +1700.00」，橙色高亮「金额（subtotal）：100 → 1800」。
3. 向下展开「执行留痕 / 审计时间线」：指出 `policy_checked` 事件保留 `policy_id`、`policy_version`、命中 `clause_ref`；`fields_updated` 事件记录人工改值 diff。
4. 可再打开一条重复/拆票样例（搜索 `split_01` 或 `dup_03`）：风控面板展示重复发票号/交易指纹 evidence 与历史原件 id，触发 `duplicate_policy` 第 7.1 条。
5. 一句话：**不是只给一句“拦截”，而是给出风险分、检查项、对比值和可追溯原件，人工知道为什么拦、该看哪里。**

## 1:50–2:25 评测台：用数据说话

1. 打开 `docs/eval_report.html` 或 `eval/report.md`（README 中也有同一份真实数字）。
2. 讲核心对比（来自本次真实运行）：基线硬编码政策的端到端一次通过率 **63.3% (19/30)**、违规拦截召回 **41.2% (7/17)**；ReimburseGuard rule 模式 **100% (30/30)**、违规召回 **100% (17/17)**，误报率 0%，平均耗时约 0.83 秒/用例。
3. 强调口径：同一份 30 条合成数据、同一 OCR/字段抽取，只替换决策路径；全部为程序生成的虚拟票据；`rule` 模式离线运行，token 成本为 0；`llm` 模式真实调用结果单列在 README，不与离线的 rule 指标混报。
4. 切到终端运行：

```bash
python -m eval.run --mode rule
python -m eval.run --mode rule --engine baseline
python -m pytest tests -q
```

  预期：30 条用例全部 PASS；pytest 输出 `113 passed`（实际以当前仓库为准）。

## 2:25–3:00 合规票据闭环：规则拦截之外，正常票据仍能走到提交确认

1. 打开政策中心或处理台，保持截图用的 `RUN_AUTOMATION=0` 演示服务；回到处理台搜索 `normal_01.png` 并打开工作台。
2. 说明这张合规发票：单笔 109 元、购买方抬头匹配、交易已匹配、风险分 0、政策 pass、字段置信度通过。
3. 在左侧审批卡点击「批准提交」：`RUN_AUTOMATION=0` 会记录模拟提交留痕，`RUN_AUTOMATION=1` 时由 Playwright 打开隔离浏览器填写 `/expense/new` 并提交，同时保存截图、日志和审计。
4. 收尾：**“政策可配置、风险可拦截、效果可度量、放行有确认”——这就是 ReimburseGuard 智票风控 Agent。**

---

## 常见追问

- **为什么基线只有 41.2% 的拦截召回？** 基线只比较原始发票号、文件哈希和硬编码金额/类别阈值；不规范化全角空格、不查指纹、不查拆票、不校验抬头、不记录人工改值，也没有政策版本和条款。
- **为什么不直接用 LLM 做判断？** 合规/金额/查重需要确定性、可解释、可审计；LLM 只用于字段抽取与受控 Agent 规划，政策与风控引擎是确定性的规则层，无 Key 也能稳定运行。
- **试算会改数据吗？** 不会。`/api/policies/simulate` 只调用求值引擎和风险检查，不写 `documents`、`policy_evaluations` 或审计。
- **怎么切换政策版本？** 政策中心点击「复制为新版本」生成草稿，编辑规则后点「激活此版本」；被替换的 active 版本自动变为 archived，历史评估仍保留版本号与条款引用。
