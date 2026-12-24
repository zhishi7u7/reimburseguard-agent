# 交接记录：LLM 稳定性修复

状态：**已完成**（2026-12-24）

## 本轮完成内容

1. **票据类型规范化**（`app/schemas.py`）
   - “增值税电子普通发票 / 餐饮小票 / 电子收据”等统一归一为“发票 / 小票 / 收据”。
   - 修复 LLM 返回详细票据类型时，“发票号码缺失”校验被绕过的问题。
2. **LLM 请求确定性**（`app/llm.py`）
   - `LLM_THINKING=disabled` 时补充 `temperature=0.1`，保留 `extra_body={"thinking":{"type":"disabled"}}`。
3. **LLM 输出清理与字段合并**（`app/llm.py`）
   - 强化抽取提示词；LLM 空字符串 / 空数组不覆盖规则兜底，尤其保留 `line_items`。
   - `invoice_code` 与 `invoice_number` 相同时清空可疑发票代码及对应置信度。
4. **Agent 提示词减少误转人工**（`app/agent.py`）
   - `invoice_code` 等可选字段缺失或置信度为 0 不触发人工复核；只对真实校验错误、关键字段风险、明细低置信、重复或政策 warning/blocked 转人工。
5. **文档与报告**
   - README、演示脚本、Phase 0 说明、可视化评测报告文案已同步真实 LLM 实测结果。
   - 真实 LLM 报告保存于 `eval/llm_report/report.json` 与 `report.md`。

## 最终验证结果

- 后端：**117 passed**
- 前端：**68 passed**（21 文件），`npm run build` 成功
- 离线评测：`rule` 30/30；`baseline` 19/30（63.3%）；rule 违规拦截 17/17、风险转人工 20/20、误报 0/10
- 真实 LLM 评测（`deepseek-v4-pro`、`thinking=disabled`、`max_tokens=2000`，30 条合成用例）：
  - 端到端 **30/30（100%）**
  - 字段 **390/390（100%）**
  - 违规拦截 **17/17（100%）**
  - 风险转人工 **20/20（100%）**
  - 误报 **0/10**
  - 平均耗时 **28.03 秒/用例**
  - Token **724,806**（prompt 693,719 / completion 31,087）；未配置单价，报告成本按 0 计
- 最终实时 LLM 冒烟（隔离数据库）：正常确认提交、超限拦截、重复拦截、人工改值风险、缺发票号阻断全部通过。
- API Key 仅注入运行进程环境，未写入仓库或本文件。

## 待办

无。
