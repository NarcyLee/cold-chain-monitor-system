# templates 页面模板模块

## 1. 模块职责

`templates/` 存放 Web 管理端 Jinja2 页面模板，共 **26 个文件**（`base.html` 骨架、`layout.html` 顶栏/侧栏/内容区、24 页面 P01～P24）。模板只返回页面骨架，页面数据一律通过 `/api` 接口获取；权限在**后端接口强制校验**，前端仅按角色隐藏入口作为辅助（`docs/页面规划说明书.md`）。

## 2. 目录内文件清单及作用

| 文件 | 对应页面 |
| --- | --- |
| `base.html` / `layout.html` | 全站骨架与导航布局（`data-roles` 控制导航显隐） |
| `login.html` | P01 登录页 |
| `accounts.html` / `archives.html` | P02 账号与日志、P03 基础档案 |
| `batches.html` / `monitor.html` / `alarms.html` | P04 批次管理、P05 温湿度看板、P06 告警 |
| `quality.html` / `trace.html` / `routes.html` | P07 质检、P08 溯源、P09 运输路线 |
| `notifications.html` / `thresholds.html` / `dashboard.html` | P10 站内通知、P11 阈值模板、P12 生命周期看板 |
| `equipment.html` / `statistics.html` / `audit.html` | P13 设备台账、P14 统计报表、P15 审计分析 |
| `dictionary.html` / `gateway.html` / `maintenance.html` | P16 数据字典、P17 API 网关、P18 维保工单（FR-22） |

## 3. 对外暴露的能力

- 由 `route/page_bp.py` 渲染返回；`layout.html` 提供统一导航与角色显隐（`data-roles`）。
- 表格增强通过 `<table data-table-enhance>` 声明启用（`static/js/table-enhance.js`）。

## 4. 关键约束与核心规则

- **模板语法极简**：仅 `extends`、`block`、`url_for('static', filename=...)` 三类结构，便于 E2E 离线渲染（`e2e/render-templates.mjs`）。
- **权限辅助性**：前端隐藏入口不能替代后端鉴权（`AGENTS.md` 禁止事项）。
- **HTML 规范**：标签/属性小写、属性值双引号、标签配对、id 唯一、无重复属性（`.htmlhintrc`）。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改页面布局、表单、弹窗或导航时加载本节与 `docs/页面规划说明书.md`。

- **命名规范**：模板文件与 `static/js/pages/<name>.js` 同名；页面 id 前缀区分模块（如 `e-`、`m-`）。
- **新增页面流程**：建模板 → `page_bp.py` 加路由 → `layout.html` 加导航（`data-roles`）→ 对应页面 JS → 同步页面规划说明书与 `docs/api.md` 接口清单。
- **禁止事项**：不得在模板中写业务规则判定；不得引入后端未开放接口；不得改动表格增强的纯前端约束（不调用后端接口）。
- **评审与基线**：按需加载 `review/code-review.md` L2；`npm run lint:html`（htmlhint）与 `python check_all.py` 6/6 通过（基线 100 接口、24 页面、1119 项 pytest）。