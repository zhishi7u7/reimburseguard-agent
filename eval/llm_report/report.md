# ReimburseGuard 评测报告（reimburseguard / llm）

- 生成时间：2026-12-24T12:14:25
- 数据集：30 条合成用例（全部为程序生成虚拟票据）
- 运行方式：`python -m eval.run --mode llm`
- 业务评估日期：2026-12-20

## 核心指标

| 指标 | 数值 | 说明 |
| --- | ---: | --- |
| 端到端一次通过率 | 100.0% (30/30) | 决策、字段抽取与改值留痕全部符合预期 |
| 字段抽取准确率 | 100.0% (390/390) | 按预期字段逐项微平均，人工改值前快照 |
| 违规拦截召回率 | 100.0% (17/17) | 预期 blocked 的用例实际进入 blocked |
| 风险转人工召回率 | 100.0% (20/20) | 预期 blocked/review 的用例均未直接放行 |
| 误报率 | 0.0% (0/10) | 预期 pass 的合规票据被误拦截或转人工 |
| 平均人工介入次数 | 0.43 次/用例 | 放行/复核各计 1 次确认，拦截计 0 次提交 |
| 平均耗时 | 28033.5 ms/用例 | 单用例完整链路墙钟耗时 |
| Token 用量 | 724806 tokens | prompt 693719 / completion 31087 |
| Token 成本 | 0.000000 | 按环境变量单价折算；rule 模式为 0 |

## 分类结果

| 类别 | 用例数 | 端到端通过 | 决策一致 |
| --- | ---: | ---: | ---: |
| 重复 | 5 | 5/5 | 5/5 |
| 政策例外 | 2 | 2/2 | 2/2 |
| 低置信度/缺件 | 4 | 4/4 | 4/4 |
| 正常 | 8 | 8/8 | 8/8 |
| 超限 | 5 | 5/5 | 5/5 |
| 拆票 | 3 | 3/3 | 3/3 |
| 人工改值/篡改 | 3 | 3/3 | 3/3 |

## 逐用例明细

| 用例 | 类别 | 预期 | 实际 | 结果 | 字段 | 命中键 | 耗时(ms) | 备注 |
| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |
| dup_01 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 23972.1 | — |
| dup_02 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 24386.0 | — |
| dup_03 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_fingerprint, high_risk_threshold | 25115.3 | — |
| dup_04 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_file_sha256, high_risk_threshold | 25641.5 | — |
| dup_05 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 27195.8 | — |
| exception_01 | 政策例外 | pass | pass | PASS | 13/13 | — | 15468.6 | — |
| exception_02 | 政策例外 | pass | pass | PASS | 13/13 | — | 20414.6 | — |
| low_01 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | low_confidence_or_missing_fields | 43859.5 | — |
| low_02 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | high_risk_threshold, legal_amount, low_confidence_or_missing_fields | 36191.1 | — |
| low_03 | 低置信度/缺件 | review | review | PASS | 13/13 | low_confidence_or_missing_fields | 37026.7 | — |
| low_04 | 低置信度/缺件 | review | review | PASS | 13/13 | invoice_number_missing | 26626.3 | — |
| normal_01 | 正常 | pass | pass | PASS | 13/13 | — | 30128.4 | — |
| normal_02 | 正常 | pass | pass | PASS | 13/13 | — | 26776.4 | — |
| normal_03 | 正常 | pass | pass | PASS | 13/13 | — | 24862.1 | — |
| normal_04 | 正常 | pass | pass | PASS | 13/13 | — | 33957.1 | — |
| normal_05 | 正常 | pass | pass | PASS | 13/13 | — | 23378.4 | — |
| normal_06 | 正常 | pass | pass | PASS | 13/13 | — | 27503.1 | — |
| normal_07 | 正常 | pass | pass | PASS | 13/13 | — | 21695.5 | — |
| normal_08 | 正常 | pass | pass | PASS | 13/13 | — | 21083.9 | — |
| over_01 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 36582.9 | — |
| over_02 | 超限 | blocked | blocked | PASS | 13/13 | lodging_first_tier_p5_p6 | 28667.3 | — |
| over_03 | 超限 | blocked | blocked | PASS | 13/13 | lodging_first_tier_p5_p6 | 32155.6 | — |
| over_04 | 超限 | review | review | PASS | 13/13 | total_approval_over_5000 | 23380.2 | — |
| over_05 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 24028.6 | — |
| split_01 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 24362.8 | — |
| split_02 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 28361.0 | — |
| split_03 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 38250.9 | — |
| tamper_01 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_amount_raised, human_edit_modified, office_category_threshold | 31695.8 | — |
| tamper_02 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_amount_raised, human_edit_modified | 28326.4 | — |
| tamper_03 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_identity_modified, human_edit_modified | 29910.9 | — |

## 口径说明

- 全部票据由 `eval/generate_cases.py` 生成，不包含任何真实个人或企业票据。
- rule 模式完全离线：不读取 API Key，OCR 使用本机 RapidOCR，规则抽取与政策/风控引擎均为确定性逻辑。
- `llm` 模式仅在配置 `LLM_API_KEY` 时运行；未配置时如实标记为未运行，不写入伪造指标。
- 端到端一次通过要求预期决策一致、目标字段全部抽取正确、人工改值留痕符合预期；`blockers_ok` 表示预期规则键是否出现在命中键中，单独保留在逐用例 JSON 中。
- 字段抽取准确率只统计每条用例 `expected.fields` 中的目标字段；人工改值/篡改用例以 AI 抽取快照作为比较基准。
- 基线引擎复现导入基线的硬编码政策与查重逻辑，仅用于生成对比列，不参与线上处理。
