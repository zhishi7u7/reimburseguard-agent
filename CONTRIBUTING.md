# Contributing / 参与贡献

Thank you for helping improve ExpenseFlow Agent. Please keep changes focused, avoid committing credentials or real financial documents, and include tests for behavior changes.

感谢你参与改进 ExpenseFlow Agent。请保持改动聚焦，不要提交密钥或真实财务票据，并为行为变更补充测试。

## Local checks / 本地检查

```powershell
python -m pytest tests -q

cd frontend
npm install
npm test -- --run
npm run build
```

Open an issue before a large architectural change so the design and compatibility impact can be discussed first.

进行较大的架构调整前，请先创建 Issue，说明设计方案及兼容性影响。
