# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

企业财务复核人员、财务管理员与报销员工。财务人员在桌面工作台批量处理票据、复核风险、配置政策与查证审计；员工使用报销预检与智能表单提交报销。

## Product Purpose

ReimburseGuard 智票风控 Agent 把企业报销从上传票据到提交入账的流程做成可审计、可配置、可拦截的受控工作台。成功意味着合规票据能快速走到人工确认与提交，异常票据被清晰拦截并留下可追溯证据，财务人员能在同一界面完成政策配置、批量处理、复核协同与审计检索。

## Positioning

不是只做 OCR 或自由运行的聊天 Agent，而是把可版本化的政策引擎、0–100 风险评分、受控 ReAct Agent、人工确认和 Playwright 浏览器提交组合在一个可离线评测的工作台中。

## Operating Context

财务人员在高频、长时间的桌面办公环境中处理票据队列、政策规则、复核风险、批量任务与审计记录；需要清晰的模块分区、紧凑但可读的信息密度、稳定的表单控件和明确的系统状态。页面同时服务本地演示与真实 LLM/规则兜底两种运行方式。

## Capabilities and Constraints

- 已有功能：票据上传与批量任务、OCR/LLM/规则字段抽取、交易匹配、政策即代码、风险评分与拦截、复核协同、员工申诉、发票查验、预算/供应商/汇率检查、报销预检、智能表单提交、审计日志、离线与真实 LLM 评测。
- 技术约束：React SPA + FastAPI + SQLite；`/expense/new` 与 `/expense/success/{id}` 为服务器模板，供 Playwright 自动填表；不破坏现有字段 name、`data-testid="submit-expense"` 与 `data-testid="success"`。
- 交互约束：不固定页面题头；左侧导航可作为工作台固定导航；所有下拉菜单与弹窗使用统一蓝白玻璃视觉；移动端不产生横向溢出。

## Brand Commitments

- 产品名：ReimburseGuard 智票风控 Agent。
- 用户确认的视觉方向：蓝白配色、透明玻璃效果、工业级可直接投入使用的工作台；背景与模块布局统一；智能表单必须是清晰可见的独立页面并带成功反馈。
- 不使用 emoji/Unicode 充当界面图标；交互图标统一线性 SVG 图标库。

## Evidence on Hand

- 合成演示数据与截图：`data/showcase.db`、`docs/assets/screenshots/`。
- 真实 LLM 评测报告：`eval/llm_report/report.md`。
- 规则与参考方案评测：`eval/report.md`、`eval/reference_report.md`。
- 原型约束与视觉参考：`docs/demo.md`、`frontend/src/styles/tokens.css`。

## Product Principles

1. 先让财务人员看懂风险与下一步，再展示数据。
2. 高风险动作必须停下来等待人工确认，系统状态始终可见。
3. 一致性胜过惊喜：导航、卡片、表单、状态标签与反馈方式在所有模块中使用同一套语言。
4. 页面服务真实工作流：可扫描、可对比、可追溯，避免装饰性结构。
5. 视觉可以透明玻璃，但正文与数据必须落在稳定白色表面上保证可读性。

## Accessibility & Inclusion

- 使用系统字体栈，正文对比度满足 WCAG AA；键盘焦点使用 2px 高对比焦点环。
- 尊重 `prefers-reduced-motion` 与 `prefers-reduced-transparency`。
- 所有交互控件至少 40px 高，移动端保留可触区域且无横向溢出。
