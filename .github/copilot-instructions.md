# ColdTrace 冷链两段溯源监测系统 —— AI 代理协作指引（Copilot / 通用代理）

本文件为 GitHub Copilot 及其他 AI 编码代理提供项目级上下文与可执行约束，与根目录 `AGENTS.md`、`.codebuddy/rules/`、`review/` 口径一致，作为多代理配置佐证。

## 项目定位
面向中小生鲜企业的冷链两段溯源监测系统，Flask + MySQL + Bootstrap/ECharts Web 管理端，附 UniApp+Capacitor 移动端（Web 镜像版）与 PyInstaller 桌面端。业务主线为「生鲜批次两段溯源 + 经典继电滞环双阈值告警 + 质检备注强制 + 后端强制权限校验」。

## 不可更改的核心边界（改动前须人工确认）
- 批次三态枚举 `new / in_storage / in_transit` 与流转顺序（BR-04）。
- 滞环五分支判定、温湿独立状态机、`NONE/TRIGGER/RELEASE` 枚举与 `temp/humidity` 告警类型（BR-01）。
- 质检备注强制规则（5001）、角色权限白名单与越权日志（BR-03）、温湿度原始数据无人工写入口（BR-05）。
- 多租户 `enterprise_id` 隔离与历史老账号兼容、FR-24 负责人首次登录强制修改（9207 锁定）。
- 全部 SQL 必须参数化，禁止字符串拼接；错误码由 `common/exception.py` 统一映射，禁止自行指定 http_status。

## 目录约定
- `cold_chain/`：`model`（DAO，唯一 SQL 出口）→ `service`（业务规则）→ `dto`（入参校验）→ `route`（HTTP 接口），分层调用不跨层；`common/` 放公共校验/异常/常量；`db/schema.sql` 为建表唯一来源。
- `uniapp/`：UniApp 源码（26 页面全量对齐 Web 24 页），`utils/config.js` 内置服务地址由 `android-app/tools/build_web.py` 注入。
- `docs/`：全套正式报告与 RePPIT 文档；`review/` 分粒度评审清单；`skills/SKILL.md` 文档同步校验流程。

## 当前基线（统计口径唯一真相）
以根目录 `AGENTS.md` 第 76 行基线为唯一事实源：23 业务蓝图、100 个 HTTP 接口、22 张数据表、24 Web 页面（移动端 26 页面全量对齐 Web）、1119 项 pytest、67 项前端工具单测、覆盖率 89.11%、FR-01～FR-24。任何文档改动须同步全部出现处，对照 `review/doc-consistency-checklist.md`，不在本文件复制具体数字以免口径漂移。

## 提交前门禁
`python check_all.py --no-color` 须 6/6 通过（ruff / black / isort / pytest / ESLint / htmlhint）；前端工具补 `web-tests/*.test.js` 并跑 `npm run test:web`。完整开发约束见 `AGENTS.md` 第 4、8 章与 `.codebuddy/rules/forbidden.md`。
