# e2e/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充端到端测试目录专属约束，根文件规则全部继承生效。

## 1. 目录用途
轻量 Playwright E2E 测试：把 `cold_chain/templates/*.html` 离线渲染为静态 HTML，通过 `page.route` 拦截 `/api` 请求并以 mock 后端驱动，验证"登录→建批次→入库→出库→告警→质检→溯源"主链路（3 项 E2E）。**不启动 Flask、不连 MySQL**，与功能测试（monkeypatch 隔离数据库）互补。

## 2. 包含文件
| 文件/目录 | 说明 |
| --- | --- |
| `render-templates.mjs` | 渲染器：把 `cold_chain/templates/*.html` 渲染到 `e2e/pages/`（源码模板） |
| `mock-backend.mjs` | `/api` 请求 mock 与状态流转引擎 |
| `full-flow.spec.mjs` | Playwright 用例：全链路 3 项 E2E |
| `run-e2e.mjs` | 运行包装器：解析测试输出判定成败，测试通过后主动结束子进程，保证门禁获得确定退出码 |
| `pages/` | 模板渲染产物（脚本生成，随仓库同步，含 base/layout 与各业务页快照） |
| `playwright.config.mjs`（根目录） | Playwright 配置（浏览器回退到本机已装最高版本 chromium） |
| `README.md` | 模块职责、文件清单、运行方式、约束与项目规约 |

## 3. 执行方式
```bash
# 首次运行需下载 Chromium 内核
npx playwright install chromium

# 运行全链路 E2E（先渲染模板再执行，npm run e2e 调用 run-e2e.mjs）
npm run e2e

# 仅重新渲染模板（修改 cold_chain/templates/ 或 layout.html 后）
npm run e2e:render
```
`run-e2e.mjs` 包装器监听测试输出中的 `ok`/`failed` 结果行，规避沙箱下 Chromium 子进程未回收导致 CLI 挂起的问题；测试本身仍由 Playwright 真实执行。

## 4. 边界约束
1. **不连真实后端**：全部接口交互由 `mock-backend.mjs` 完成，不启动 Flask、不与本地数据库交互。
2. **模板产物同步**：修改页面模板或 `layout.html` 后必须重新运行 `npm run e2e:render` 并提交 `e2e/pages/`，保持与源码一致；渲染快照与 `cold_chain/templates/` 逐页对应。
3. **mock 口径一致**：mock 返回结构、状态流转与错误码须与 `docs/api.md`、`docs/error_spec.md` 一致；不新增后端接口、不改业务规则。
4. **不替代后端与前端单测**：E2E 只覆盖主链路冒烟；后端权限与业务规则由 pytest（1119 项）覆盖，前端纯函数由 `web-tests/`（67 项）覆盖。
5. **进程干净退出**：使用 `run-e2e.mjs` 包装器而非直接调用 Playwright CLI，确保门禁可获得确定的 0/1 退出码。

## 5. 验收标准
- `npm run e2e` 3/3 通过（全链路、质检备注强制、登录失败），进程正常退出、无挂起。
- 修改模板后 `e2e/pages/` 与 `cold_chain/templates/` 同步，无过期快照。
- mock 返回结构与 `docs/api.md` 一致；`check_all.py` 6/6 PASS（E2E 为本地运行，不纳入该六项门禁）。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
23 业务蓝图、100 接口、22 表、24 Web 页面、1119 项 pytest、67 项前端工具单测、3 项 E2E、覆盖率 89.11%；FR-01～FR-24、BR-01～BR-05。

## 按需加载
- 改页面模板或导航前：`review/code-review.md` L1～L2、`e2e/README.md`；涉及权限/上传时加载 `review/security-review-checklist.md`。
- 接口与错误码口径：`docs/api.md`、`docs/error_spec.md`。
