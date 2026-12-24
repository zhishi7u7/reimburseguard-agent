# ReimburseGuard 智票风控 Agent · Design System

> Impeccable 重构后的前端设计契约（Operate 模式）

## 方向

**Industrial Blue · White Glass Workbench**：面向企业财务人员的蓝白工业工作台。透明玻璃只用于导航与临时浮层，数据与长内容落在稳定白色实心卡片上，保证长时间办公的可读性与秩序感。

## 色彩

| 角色 | Token | 值 |
| --- | --- | --- |
| 页面画布 | `--color-paper` | `#F2F7FE` |
| 主要内容文字 | `--color-ink` | `#0F2742` |
| 次要文字 | `--muted` | `#5B6F87` |
| 主操作蓝 | `--primary` | `#2563EB` |
| 深蓝 | `--primary-dark` | `#1D4ED8` |
| 天蓝强调 | `--accent` | `#0EA5E9` |
| 成功 | `--pass-ink` | `#0F766E` |
| 警告 | `--warn` | `#B45309` |
| 拦截/错误 | `--danger` | `#DC2626` |
| 卡片表面 | `--surface-solid-content` | `#FFFFFF` |
| 玻璃雾面 | `--surface-tinted-glass` | `rgba(245, 250, 255, 0.9)` |

背景使用固定满视口的冷蓝渐层、浅蓝径向光晕与细网格/等高线场景，为侧栏、顶部栏与玻璃菜单提供可见折射细节。

## 字体

- 系统字体栈：`-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif`。
- UI 标题 `28px / 600`，页面标题 `30px / 600`，模块标题 `18px / 600`，正文 `14px / 400`，标签 `11–12px / 600`。
- 不使用展示衬线、发光文字或作为装饰的等宽字体；等宽仅用于 ID、JSON 与条款数据。

## 布局

- 桌面端：左侧 `232px` 玻璃分组导航 + 右侧主工作区。
- 顶部工作台栏为普通文档流（非 sticky），滚动时随页面离开，不遮挡内容。
- 主内容最大宽度 `1320px`，卡片内边距 `18–20px`，模块节奏 `12–16px`。
- 移动端（≤1024px）：侧栏折叠为顶部横向滚动导航；卡片改为单列，页面横向溢出为 0。

## 组件

- **卡片**：白色实底、`16px` 圆角、`1px #DCE7F5` 细边框、轻中性阴影；不使用单侧强调条。
- **按钮**：`40px` 高、`10px` 圆角；主按钮蓝渐变，次按钮浅蓝底蓝字，幽灵按钮白底细边框；按压 `scale(0.975)`。
- **输入/选择**：`40px` 高、`10px` 圆角、`#F8FBFF` 填充；所有下拉使用自定义蓝白玻璃菜单，不使用原生下拉弹层。
- **标签**：`6px` 圆角的小型状态胶囊；通过、警告、拦截使用语义色背景与高对比文字。
- **数据行**：浅蓝底、细边框、`10px` 圆角，hover 变为纯白 + 蓝色边框。
- **玻璃层**：侧栏、菜单、弹窗为蓝白磨砂；Chromium 下叠加 SVG 位移折射，其他浏览器自动退化为模糊（含减少透明度回退）。

## 动效与可访问性

- 菜单入场 `180ms ease-out`，交互反馈 `150–200ms`，不使用回弹/弹跳缓动。
- 键盘焦点统一为 `2px #2563EB` 高对比轮廓。
- 支持 `prefers-reduced-motion` 与 `prefers-reduced-transparency`。
- 图标统一使用 Lucide 线性 SVG；不使用 emoji 或 Unicode 充当交互图标。
- 已移除装饰性 eyebrow/kicker、表单装饰性步骤编号与单侧强调条。

## 页面覆盖

- 处理台 `/`、政策中心 `/policies`、任务中心 `/tasks`、报销预检 `/precheck`、审计日志 `/audit`、复核工作台 `/documents/:id`。
- 独立服务器模板：智能表单 `/expense/new` 与成功回执 `/expense/success/:id` 使用同一套侧栏、顶部栏、背景与表单语言。
- 保留 Playwright 自动化契约：字段 `name`、`data-testid="submit-expense"`、`data-testid="success"` 均未更改。
