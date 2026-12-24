# Phase 0 基线记录

- 基线快照：导入时仓库提交 `002168d`（原始项目按 MIT 保留 `LICENSE` 与版权声明）
- 获取方式：GitHub `git clone` 在当前网络出现 HTTP/2 framing / empty reply，改用 codeload 下载快照压缩包后解压，无内容改动
- 工作目录：本机 macOS，Apple Silicon；Python 3.12.13 虚拟环境 `.venv`

## 环境问题与处理

1. **系统 Python 3.13 无法安装 rapidocr_onnxruntime**
   - 现象：`pip install -r requirements.txt` 报 `No matching distribution found for rapidocr_onnxruntime>=1.4.4`，该包 1.4.4 要求 Python <3.13。
   - 处理：使用本机 Python 3.12 创建 `.venv`，成功安装 FastAPI、Playwright、RapidOCR、pypdf、reportlab、pyyaml 等全部依赖；未降级跳过 OCR。
2. **Playwright Chromium 首次下载较慢**
   - `python -m playwright install chromium` 后台下载约 6 分钟完成，后续测试与截图正常使用。
3. **前端依赖**
   - `cd frontend && npm install` 正常完成，Vite 7 + React 19 + Vitest 4。
4. **旧测试日期依赖**
   - 基线测试样例日期集中在 2026-06/07；加入默认 60 天提交时限后，使用 `tests/conftest.py` 将旧夹具业务日期固定为 `APP_TODAY=2026-07-10`，新测试显式传 `evaluation_date`。业务代码默认使用真实日期，未对生产逻辑写死日期。

## 基线测试结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 后端 pytest | `python -m pytest tests -q` | 84 passed, 1 skipped（安装 Chromium 后重跑全部通过） |
| 前端 Vitest | `cd frontend && npm test -- --run` | 62 passed（19 files） |
| 前端构建 | `cd frontend && npm run build` | 成功 |
| 7 张演示票据 | 通过 TestClient 走上传 → agent-run | OCR/匹配/政策/审计链路跑通；PDF 表格明细原先抽取为空，后续修复了表格行识别并规范了演示样本税号 |

## 基线 vs 改进后评测

基线阶段尚未有评测台；在 Phase 3 新增 `eval/` 后，用 `eval/baseline_engine.py` 复现基线硬编码政策与简单查重逻辑，在同一份 30 条合成用例上运行 `python -m eval.run --mode rule --engine baseline`，结果写入 `eval/baseline_report.json`。真实对比数字与指标口径见 [README](../README.md#评测台) 与 [eval/report.md](../eval/report.md)。

摘要：基线端到端一次通过率 63.3%（19/30），违规拦截召回 41.2%（7/17），风险转人工召回 50.0%（10/20）；改进后 rule 模式分别为 100%、100%、100%，误报率 0%。本文件记录 Phase 0 基线环境；当时未配置 `LLM_API_KEY`，`llm` 模式未运行，未编造任何 LLM 指标。后续真实 LLM 实测另见 README。
