# ReimburseGuard 评测报告（reimburseguard / rule）

- 生成时间：2026-12-23T23:03:11
- 数据集：30 条合成用例（全部为程序生成虚拟票据）
- 运行方式：`python -m eval.run --mode rule`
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
| 平均耗时 | 832.6 ms/用例 | 单用例完整链路墙钟耗时 |
| Token 用量 | 0 tokens | prompt 0 / completion 0 |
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
| dup_01 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 1033.5 | — |
| dup_02 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 835.5 | — |
| dup_03 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_fingerprint, high_risk_threshold | 792.9 | — |
| dup_04 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_file_sha256, high_risk_threshold | 813.6 | — |
| dup_05 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_expense, duplicate_invoice_number, high_risk_threshold | 823.4 | — |
| exception_01 | 政策例外 | pass | pass | PASS | 13/13 | — | 857.2 | — |
| exception_02 | 政策例外 | pass | pass | PASS | 13/13 | — | 856.3 | — |
| low_01 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | low_confidence_or_missing_fields | 760.9 | — |
| low_02 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | high_risk_threshold, legal_amount, low_confidence_or_missing_fields | 701.9 | — |
| low_03 | 低置信度/缺件 | review | review | PASS | 13/13 | low_confidence_or_missing_fields | 768.0 | — |
| low_04 | 低置信度/缺件 | review | review | PASS | 13/13 | invoice_number_missing | 757.8 | — |
| normal_01 | 正常 | pass | pass | PASS | 13/13 | — | 952.2 | — |
| normal_02 | 正常 | pass | pass | PASS | 13/13 | — | 886.4 | — |
| normal_03 | 正常 | pass | pass | PASS | 13/13 | — | 857.4 | — |
| normal_04 | 正常 | pass | pass | PASS | 13/13 | — | 870.6 | — |
| normal_05 | 正常 | pass | pass | PASS | 13/13 | — | 818.1 | — |
| normal_06 | 正常 | pass | pass | PASS | 13/13 | — | 657.5 | — |
| normal_07 | 正常 | pass | pass | PASS | 13/13 | — | 836.8 | — |
| normal_08 | 正常 | pass | pass | PASS | 13/13 | — | 884.8 | — |
| over_01 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 840.3 | — |
| over_02 | 超限 | blocked | blocked | PASS | 13/13 | lodging_first_tier_p5_p6 | 866.3 | — |
| over_03 | 超限 | blocked | blocked | PASS | 13/13 | lodging_first_tier_p5_p6 | 872.9 | — |
| over_04 | 超限 | review | review | PASS | 13/13 | total_approval_over_5000 | 862.0 | — |
| over_05 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 845.1 | — |
| split_01 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 837.2 | — |
| split_02 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 871.2 | — |
| split_03 | 拆票 | blocked | blocked | PASS | 13/13 | split_invoice_suspected | 852.7 | — |
| tamper_01 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_amount_raised, human_edit_modified, office_category_threshold | 857.5 | — |
| tamper_02 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_amount_raised, human_edit_modified | 663.2 | — |
| tamper_03 | 人工改值/篡改 | blocked | blocked | PASS | 13/13 | high_risk_threshold, human_edit_identity_modified, human_edit_modified | 845.8 | — |

## 口径说明

- 全部票据由 `eval/generate_cases.py` 生成，不包含任何真实个人或企业票据。
- rule 模式完全离线：不读取 API Key，OCR 使用本机 RapidOCR，规则抽取与政策/风控引擎均为确定性逻辑。
- `llm` 模式仅在配置 `LLM_API_KEY` 时运行；未配置时如实标记为未运行，不写入伪造指标。
- 端到端一次通过要求预期决策一致、目标字段全部抽取正确、人工改值留痕符合预期；`blockers_ok` 表示预期规则键是否出现在命中键中，单独保留在逐用例 JSON 中。
- 字段抽取准确率只统计每条用例 `expected.fields` 中的目标字段；人工改值/篡改用例以 AI 抽取快照作为比较基准。
- 基线引擎复现导入基线的硬编码政策与查重逻辑，仅用于生成对比列，不参与线上处理。
