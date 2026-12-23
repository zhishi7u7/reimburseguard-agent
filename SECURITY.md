# Security Policy / 安全说明

## Reporting a vulnerability / 报告漏洞

Please do not disclose security vulnerabilities in a public issue. Use GitHub's private vulnerability reporting for this repository when available, or contact the maintainer through the GitHub profile associated with this project.

请勿在公开 Issue 中披露安全漏洞。请优先使用本仓库的 GitHub 私密漏洞报告功能，或通过项目维护者的 GitHub 主页联系维护者。

## Credential handling / 密钥管理

- Keep `LLM_API_KEY` only in local environment variables or `.env.local`.
- Never commit real receipts, bank data, employee identifiers, access tokens, or production databases.
- Sample documents in this repository are synthetic and intended for development and testing only.

- `LLM_API_KEY` 只能保存在本机环境变量或 `.env.local` 中。
- 请勿提交真实票据、银行数据、员工身份信息、访问令牌或生产数据库。
- 仓库中的样例票据均为合成数据，仅供开发和测试。
