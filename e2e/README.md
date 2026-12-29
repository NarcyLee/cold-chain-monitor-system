# e2e 全链路端到端测试模块

## 1. 模块职责

`e2e/` 为轻量 Playwright E2E 测试：将 Jinja2 模板离线渲染为静态 HTML，通过 `page.route` 拦截 `/api` 请求并用 mock 后端驱动，验证"登录→建批次→入库→出库→告警→质检→溯源"主链路；**不启动 Flask、不连 MySQL**。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `render-templates.mjs` | 渲染器：把 `cold_chain/templates/*.html` 渲染到 `e2e/pages/`（20 个模板） |
| `mock-backend.mjs` | `/api` 请求 mock 与状态流转引擎 |
| `full-flow.spec.mjs` | Playwright 用例：全链路 3 项 E2E |
| `run-e2e.mjs` | 运行包装器：解析结果并保证测试通过后进程干净退出 |
| `pages/` | 渲染产物（脚本生成，随仓库同步） |

## 3. 对外暴露的能力

- 运行：`npm run e2e`（先渲染模板再执行）；仅渲染：`npm run e2e:render`。
- 首次运行需 `npx playwright install chromium`。

## 4. 关键约束与核心规则

- **不连真实后端**：全部接口交互由 mock 完成，不与本地数据库交互。
- **模板渲染产物同步**：修改模板或 `layout.html` 后须重新运行 `npm run e2e:render` 并提交 `e2e/pages/`，保持与源码一致。
- **mock 口径与后端一致**：mock 返回结构、错误码与 `docs/api.md` 保持一致。

## 5. 项目规约（工程规范）

**加载时机**：修改页面模板、导航或 mock 链路时加载本节。

- **命名与结构**：使用 `.mjs` 模块；用例 `*.spec.mjs`；mock 场景与真实接口路径一一对应。
- **禁止事项**：不得在 E2E 中启动真实 Flask 服务、不得依赖外网、不得修改业务代码以迁就测试。
- **评审与基线**：按需加载 `review/code-review.md` L1；提交前 `python check_all.py` 6/6（基线 3 项 E2E、67 项前端单测、1119 项 pytest）。