# ReimburseGuard 评测报告（baseline / rule）

- 生成时间：2026-12-23T22:54:54
- 数据集：30 条合成用例（全部为程序生成虚拟票据）
- 运行方式：`python -m eval.run --mode rule`（基线引擎）
- 业务评估日期：2026-12-20

## 核心指标

| 指标 | 数值 | 说明 |
| --- | ---: | --- |
| 端到端一次通过率 | 63.3% (19/30) | 决策、字段抽取与改值留痕全部符合预期 |
| 字段抽取准确率 | 100.0% (390/390) | 按预期字段逐项微平均，人工改值前快照 |
| 违规拦截召回率 | 41.2% (7/17) | 预期 blocked 的用例实际进入 blocked |
| 风险转人工召回率 | 50.0% (10/20) | 预期 blocked/review 的用例均未直接放行 |
| 误报率 | 0.0% (0/10) | 预期 pass 的合规票据被误拦截或转人工 |
| 平均人工介入次数 | 0.77 次/用例 | 放行/复核各计 1 次确认，拦截计 0 次提交 |
| 平均耗时 | 770.6 ms/用例 | 单用例完整链路墙钟耗时 |
| Token 用量 | 0 tokens | prompt 0 / completion 0 |
| Token 成本 | 0.000000 | 按环境变量单价折算；rule 模式为 0 |

## 分类结果

| 类别 | 用例数 | 端到端通过 | 决策一致 |
| --- | ---: | ---: | ---: |
| 重复 | 5 | 3/5 | 3/5 |
| 政策例外 | 2 | 2/2 | 2/2 |
| 低置信度/缺件 | 4 | 4/4 | 4/4 |
| 正常 | 8 | 8/8 | 8/8 |
| 超限 | 5 | 2/5 | 2/5 |
| 拆票 | 3 | 0/3 | 0/3 |
| 人工改值/篡改 | 3 | 0/3 | 0/3 |

## 逐用例明细

| 用例 | 类别 | 预期 | 实际 | 结果 | 字段 | 命中键 | 耗时(ms) | 备注 |
| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |
| dup_01 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_invoice_number | 890.9 | — |
| dup_02 | 重复 | blocked | pass | FAIL | 13/13 | — | 802.3 | 缺命中键: duplicate_invoice_number |
| dup_03 | 重复 | blocked | pass | FAIL | 13/13 | — | 795.1 | 缺命中键: duplicate_fingerprint |
| dup_04 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_file_sha256 | 814.8 | — |
| dup_05 | 重复 | blocked | blocked | PASS | 13/13 | duplicate_invoice_number | 789.9 | — |
| exception_01 | 政策例外 | pass | pass | PASS | 13/13 | — | 805.0 | — |
| exception_02 | 政策例外 | pass | pass | PASS | 13/13 | — | 785.8 | — |
| low_01 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | — | 732.3 | 缺命中键: low_confidence_or_missing_fields |
| low_02 | 低置信度/缺件 | blocked | blocked | PASS | 13/13 | — | 672.4 | 缺命中键: low_confidence_or_missing_fields,legal_amount |
| low_03 | 低置信度/缺件 | review | review | PASS | 13/13 | — | 758.8 | 缺命中键: low_confidence_or_missing_fields |
| low_04 | 低置信度/缺件 | review | review | PASS | 13/13 | invoice_number_missing | 763.6 | — |
| normal_01 | 正常 | pass | pass | PASS | 13/13 | — | 866.6 | — |
| normal_02 | 正常 | pass | pass | PASS | 13/13 | — | 897.8 | — |
| normal_03 | 正常 | pass | pass | PASS | 13/13 | — | 760.8 | — |
| normal_04 | 正常 | pass | pass | PASS | 13/13 | — | 774.4 | — |
| normal_05 | 正常 | pass | pass | PASS | 13/13 | — | 770.5 | — |
| normal_06 | 正常 | pass | pass | PASS | 13/13 | — | 578.5 | — |
| normal_07 | 正常 | pass | pass | PASS | 13/13 | — | 753.6 | — |
| normal_08 | 正常 | pass | pass | PASS | 13/13 | — | 786.4 | — |
| over_01 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 775.3 | — |
| over_02 | 超限 | blocked | pass | FAIL | 13/13 | — | 745.3 | 缺命中键: lodging_first_tier_p5_p6 |
| over_03 | 超限 | blocked | pass | FAIL | 13/13 | — | 781.0 | 缺命中键: lodging_first_tier_p5_p6 |
| over_04 | 超限 | review | pass | FAIL | 13/13 | — | 774.9 | 缺命中键: total_approval_over_5000 |
| over_05 | 超限 | blocked | blocked | PASS | 13/13 | single_amount_limit | 777.6 | — |
| split_01 | 拆票 | blocked | pass | FAIL | 13/13 | — | 751.1 | 缺命中键: split_invoice_suspected |
| split_02 | 拆票 | blocked | pass | FAIL | 13/13 | — | 781.3 | 缺命中键: split_invoice_suspected |
| split_03 | 拆票 | blocked | pass | FAIL | 13/13 | — | 765.1 | 缺命中键: split_invoice_suspected |
| tamper_01 | 人工改值/篡改 | blocked | review | FAIL | 13/13 | — | 787.4 | 缺命中键: human_edit_amount_raised,high_risk_threshold；改值留痕不符 |
| tamper_02 | 人工改值/篡改 | blocked | pass | FAIL | 13/13 | — | 598.2 | 缺命中键: human_edit_amount_raised,high_risk_threshold；改值留痕不符 |
| tamper_03 | 人工改值/篡改 | blocked | pass | FAIL | 13/13 | — | 782.3 | 缺命中键: human_edit_identity_modified,high_risk_threshold；改值留痕不符 |

## 口径说明

- 全部票据由 `eval/generate_cases.py` 生成，不包含任何真实个人或企业票据。
- rule 模式完全离线：不读取 API Key，OCR 使用本机 RapidOCR，规则抽取与政策/风控引擎均为确定性逻辑。
- `llm` 模式仅在配置 `LLM_API_KEY` 时运行；未配置时如实标记为未运行，不写入伪造指标。
- 端到端一次通过要求预期决策一致、目标字段全部抽取正确、人工改值留痕符合预期；`blockers_ok` 表示预期规则键是否出现在命中键中，单独保留在逐用例 JSON 中。
- 字段抽取准确率只统计每条用例 `expected.fields` 中的目标字段；人工改值/篡改用例以 AI 抽取快照作为比较基准。
- 基线引擎复现导入基线的硬编码政策与查重逻辑，仅用于生成对比列，不参与线上处理。
