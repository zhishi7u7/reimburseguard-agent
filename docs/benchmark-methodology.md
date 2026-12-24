# 环境说明与评测方法

本文件记录 ReimburseGuard 智票风控 Agent 的开发环境、离线评测方法和方案对照口径。

## 开发环境

- 本机 macOS，Apple Silicon；Python 3.12.13 虚拟环境 `.venv`。
- 前端：Vite 7 + React 19 + Vitest 4。

## 环境问题与处理

1. **系统 Python 3.13 无法安装 rapidocr_onnxruntime**
   - 现象：`pip install -r requirements.txt` 报 `No matching distribution found for rapidocr_onnxruntime>=1.4.4`，该包 1.4.4 要求 Python <3.13。
   - 处理：使用本机 Python 3.12 创建 `.venv`，成功安装 FastAPI、Playwright、RapidOCR、pypdf、reportlab、pyyaml 等全部依赖；未降级跳过 OCR。
2. **Playwright Chromium 首次下载较慢**
   - `python -m playwright install chromium` 后台下载约 6 分钟完成，后续测试与截图正常使用。
3. **前端依赖**
   - `cd frontend && npm install` 正常完成。
4. **固定日期演示样例**
   - 早期 7 张演示票据日期集中在 2026-06/07；引入默认 60 天提交时限后，使用 `tests/conftest.py` 将这批夹具的业务日期固定为 `APP_TODAY=2026-07-10`，新测试显式传入 `evaluation_date`。业务代码默认使用真实日期，不对生产逻辑写死日期。

## 初始工程验证记录

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 后端 pytest | `python -m pytest tests -q` | 84 passed, 1 skipped（安装 Chromium 后全部通过） |
| 前端 Vitest | `cd frontend && npm test -- --run` | 62 passed（19 files） |
| 前端构建 | `cd frontend && npm run build` | 成功 |
| 7 张演示票据 | 通过 TestClient 走上传 → agent-run | OCR/匹配/政策/审计链路跑通；PDF 表格明细已修复并规范演示样本税号 |

## 方案对照评测口径

为了量化 ReimburseGuard 智能风控方案的提升，评测台包含一个**传统硬编码方案**作为参考对照：固定金额/类别阈值、原始发票号相等判断、简单交易匹配，不包含政策版本、指纹查重、拆票识别、抬头校验、人工改值风控等能力。

同一份 30 条合成用例、同一套 OCR 与字段抽取，只替换政策/风控决策路径：

- 传统方案：`python -m eval.run --mode rule --engine reference` → `eval/reference_report.json` / `.md`
- ReimburseGuard 智能风控：`python -m eval.run --mode rule` → `eval/report.json` / `.md`
- 真实 LLM 字段抽取与 Agent：`python -m eval.run --mode llm --out-dir eval/llm_report`

对照结果摘要：传统方案端到端一次通过率 63.3%（19/30），违规拦截召回 41.2%（7/17），风险转人工召回 50.0%（10/20）；ReimburseGuard rule 模式分别为 100%、100%、100%，误报率 0%。真实 LLM 模式（`thinking=disabled`）实测 30/30、字段 390/390。详细数字与口径见 [README](../README.md#评测台) 与各评测报告。
