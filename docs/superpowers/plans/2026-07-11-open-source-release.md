# ExpenseFlow Agent Open Source Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish a secure, bilingual, reproducible public repository at `ColdMountWillow/expenseflow-agent`.

**Architecture:** Preserve the existing application architecture. The release work changes only repository metadata, public documentation, sample identities, and ignore rules before initializing and publishing Git history.

**Tech Stack:** Git, GitHub CLI, Markdown, Python/FastAPI, React/Vite, pytest, Vitest

## Global Constraints

- Never commit `.env.local`, credentials, runtime databases, uploads, or temporary files.
- Do not publish personal coursework reports, student identifiers, or the original assignment PDF.
- Use repository name `expenseflow-agent`, product name `ExpenseFlow Agent`, and MIT License.
- README must provide both Chinese and English introductions.

---

### Task 1: Prepare public repository metadata

**Files:**
- Create: `LICENSE`
- Create: `SECURITY.md`
- Create: `CONTRIBUTING.md`
- Modify: `.gitignore`
- Modify: `README.md`

- [ ] Add MIT licensing and security reporting guidance.
- [ ] Add concise contribution and local validation instructions.
- [ ] Add complete Chinese and English product introductions.
- [ ] Exclude personal reports and coursework source files.

### Task 2: Anonymize reusable fixtures

**Files:**
- Modify: `app/storage.py`
- Modify: `tests/test_enterprise_logic.py`
- Modify: `tests/test_agent_api.py`
- Modify: `frontend/src/components/ArtifactPanel.test.tsx`

- [ ] Replace personal names with a fictional test identity while preserving behavior.
- [ ] Search public source files for the original name and student number.

### Task 3: Verify the release

**Files:**
- Verify: `tests/`
- Verify: `frontend/`

- [ ] Run `python -m pytest tests -q` and require zero failures.
- [ ] Run `npm test -- --run` and require zero failures.
- [ ] Run `npm run build` and require exit code 0.
- [ ] Scan the exact staged file set for credentials and personal identifiers.

### Task 4: Publish to GitHub

**Files:**
- Create: Git metadata and GitHub repository

- [ ] Initialize `main`, stage only the approved public file set, and commit.
- [ ] Create public repository `ColdMountWillow/expenseflow-agent` and push `main`.
- [ ] Verify repository visibility, default branch, description, and URL through GitHub API.

