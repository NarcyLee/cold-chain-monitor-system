# static 静态资源模块

## 1. 模块职责

`static/` 存放 Web 管理端前端静态资源：样式、页面脚本与第三方库（`vendor/`）。脚本按页面与模板一一对应，统一经 `window.api`（`request.js`）调用后端 `/api` 接口。

## 2. 目录内文件清单及作用

| 路径 | 作用 |
| --- | --- |
| `js/request.js` | 统一请求层：注入 Bearer token、`code` 分流（0 放行 / 1002 跳转登录 / 其余抛错） |
| `js/common.js` | 公共工具：`window.App`（`escape_html`、`toast`、`to_datetime`、`pagination`、`initLayout` 按 `data-roles` 显隐） |
| `js/table-enhance.js` | 通用表格增强（纯前端）：本地排序、本页搜索、CSV 导出；仅对 `<table data-table-enhance>` 生效 |
| `js/pages/*.js` | 18 个页面脚本（`account/archives/batches/monitor/alarms/quality/trace/routes/notifications/thresholds/dashboard/equipment/statistics/audit/dictionary/gateway/maintenance/login` 等） |
| `js/report.js` | 报告导出辅助 |
| `css/` | 统一布局与样式 |
| `vendor/` | 本地化的 Bootstrap 与 ECharts（离线可用） |

## 3. 对外暴露的能力

- 页面脚本依赖 `window.App`（公共工具）与 `window.api`（请求封装）。
- `table-enhance.js` 已接入批次、告警、设备台账、API 网关、维保工单列表页；配套单测 `web-tests/table-enhance.test.js`（10 例）。

## 4. 关键约束与核心规则

- **纯前端不越权**：表格增强不调用后端接口、不改业务数据；权限仍以后端为准。
- **转义防 XSS**：动态文本经 `App.escape_html` 处理后再拼入 HTML（`review/security-review-checklist.md` F-01）。
- **路由编码**：含批次编号的跳转使用 `encodeURIComponent`（F-04）。
- **离线资源**：`vendor/` 为本地副本，不依赖外网 CDN。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改页面脚本、公共工具或前端交互时加载本节。

- **命名规范**：文件 `kebab-case` / 页面脚本 `snake_case` 与模板同名；变量 `snake_case`；统一 IIFE `(function (window) { "use strict"; ... })(window)`。
- **脚本规范**：`eslint:recommended`（`npm run lint:js`）；不引入无用全局变量；页面脚本通过 `window.api` 调用接口，不直接 `fetch`。
- **同步要求**：新增页面脚本须同步 `docs/页面规划说明书.md` 第 7 章文件组织；新增交互不得改变后端权限与业务规则。
- **评审与基线**：按需加载 `review/security-review-checklist.md`（F-01～F-04）与 `review/code-review.md` L2；提交前 `python check_all.py` 6/6（ESLint + htmlhint 通过，基线 18 页面、834 项 pytest）。