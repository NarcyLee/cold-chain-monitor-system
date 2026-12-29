---
name: cold-chain-module-loop
description: 冷链溯源课设的模块开发闭环助手。当需要新增业务模块或功能时触发，按 DB→model→service→dto→bp→单测→Web→文档同步→质量门禁 逐层实现，完成一个闭环再汇报。触发词：开发模块、按闭环做、新增功能。
agent_created: true
---

# 模块开发闭环助手

## 适用项目
面向中小生鲜企业的冷链两段溯源监测系统（Flask + MySQL + Bootstrap + ECharts）。

## 触发场景
用户要求新增模块/功能时。当前项目基线（23 蓝图 / 100 接口 / 22 表 / 24 页面、1119 项 pytest，Web + Windows 桌面端 + Android 移动端三端交付）以根目录 `AGENTS.md` 为准，按 DB→model→dto→service→bp→单测→Web→文档同步→质量门禁逐层闭环。

## 硬性约束（每次都要核对）
1. 不碰三态枚举 new/in_storage/in_transit，不新增流转业务，除非用户明确授权。
2. 不改权限规则、滞环规则、质检备注强制规则。
3. 全部参数化查询，禁止拼接 SQL。
4. 中文详细注释；snake_case 变量函数、PascalCase 类。
5. 同一逻辑仅一种实现；分层调用不跨层。
6. 错误码由 common/exception.py 统一映射，不自行指定 http_status。
7. 新增业务模块须人工授权；不得自动启动服务、仿真或推送代码。

## 执行流程（严格按序，完成一项再下一项）
1. DB：检查 schema.sql 现有表/索引是否满足；尽量复用，非必要不建新表。
2. model：新增只读/写入方法，参数化查询。
3. service：业务逻辑与异常（错误码走统一映射）。
4. dto：入参校验，复用 common/validators.py 与已有 DTO 的时间口径。
5. bp：HTTP 接口，按角色白名单鉴权（全员只读用三角色列表）。
6. 单元测试：monkeypatch model 层，不连真实数据库；覆盖成功/失败/权限分支。
7. Web：page_bp 加路由、layout 加导航、模板 + 页面 JS（走 window.api）。
8. 文档同步（最容易漏，务必逐份核对）：接口数、页面数、测试数、接口清单、权限表、术语。涉及 api.md/proposal/概要/详细/需求/数据库/页面规划/test/error_spec/答辩讲稿/README/AGENTS。
9. 质量门禁：ruff(--no-cache)、black、isort、pytest、ESLint、htmlhint 全绿后，才汇报验收。

## 环境陷阱（必记）
- 项目有两个虚拟环境：根目录 .venv 和 cold_chain/venv。用 cold_chain/venv/Scripts/python.exe。
- ruff 需加 --no-cache（缓存目录权限）。
- 统计代码行数要同时排除两个 venv，并用 cat|wc 而非 xargs wc（避免分批）。

## 汇报格式
按"约束遵守→各层交付→文档同步→质量门禁→下一步"五部分汇报，等用户确认后再进下一个模块。
