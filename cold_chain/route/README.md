# route 应用层路由模块

## 1. 模块职责

`route/` 是应用层（表现层接口），由 23 个业务 Flask 蓝图组成，承担 100 个 HTTP 接口（接口 1～100）。路由层只做三件事：参数提取与格式校验、调用业务服务、按统一结构封装响应；**不实现业务规则**（对应《详细设计说明书》第 6 章、《概要设计说明书》2.4 分层架构）。另有 `page_bp.py`（页面骨架路由）与 `quality_photo_bp.photo_static_bp`（照片静态资源），不计入 100 个业务接口。

## 2. 目录内文件清单及作用

| 文件 | 对应模块 | 蓝图前缀 | 作用 |
| --- | --- | --- | --- |
| `auth_bp.py` | M1 认证 | `/api/auth` | 登录、登出 |
| `archive_bp.py` | M4 档案 | `/api` | 冷库/车辆档案列表与增删改（6 接口） |
| `batch_bp.py` | M5 批次、M9 溯源 | `/api` | 批次新建/入库/出库/详情/列表、溯源查询 |
| `monitor_bp.py` | M6 温湿度、M7 告警 | `/api` | 温湿度数据、实时看板、告警列表与确认 |
| `quality_bp.py` | M8 质检 | `/api` | 质检提交与查询 |
| `quality_photo_bp.py` | M25 质检照片 | `/api` | 照片上传（71，仅质检员）/查询（72）及静态资源蓝图 |
| `log_bp.py` | M3 日志 | `/api` | 操作日志检索（只读） |
| `notification_bp.py` | M16 通知增强 | `/api` | 通知列表/统计/一键已读与告警推送（57～59） |
| `threshold_bp.py` | M10 品类阈值模板 | `/api` | 模板 CRUD 与批次生效阈值查询（35～39） |
| `equipment_bp.py` | M13 设备台账 | `/api` | 设备档案、校准到期、采集质量、按批次反查（44～50） |
| `maintenance_bp.py` | M26 维保工单 | `/api` | 工单列表/新增/修改/详情与校准提醒推送（73～77，FR-22） |
| `stat_bp.py` | M14 统计报表 | `/api` | 经营概览与多维分组统计（51～53，只读） |
| `audit_bp.py` | M15 审计分析 | `/api` | 审计概览、分组与异常检测（54～56，仅管理员） |
| `dict_bp.py` | M17 数据字典 | `/api` | 字典只读查询与管理员维护（60～63） |
| `config_bp.py` | M17 系统参数 | `/api` | 参数只读查询与管理员维护（64～66） |
| `transport_bp.py` | M10 运输路线 | `/api` | 运输路线管理 |
| `report_bp.py` | M19 报告导出 | `/api` | 质检报告 PDF（43）、全链路溯源报告 PDF（69） |
| `page_bp.py` | 页面路由 | 根路径 | P01～P24 页面骨架（非业务接口） |
| `__init__.py` | — | — | 包标识 |

## 3. 对外暴露的能力

各蓝图按接口声明准入角色，通过 `auth_service.check_permission` 前置校验后调用 service：

- `auth_bp`：登录（公开）、登出（已登录）。
- `archive_bp`：冷库/车辆档案 CRUD（仅管理员）。
- `batch_bp`：批次新建/入库/出库（操作员）、列表与详情（全员只读）、溯源查询。
- `monitor_bp`：温湿度数据、实时看板（全员只读）、告警列表（全员只读）、告警确认（操作员与管理员）。
- `quality_bp`：质检提交（质检员）、质检单查询（质检员与管理员）。
- `log_bp`：操作日志检索（仅管理员）。

## 4. 关键约束与核心规则

- **路由不写业务**：业务规则（权限、滞环、备注、流转）一律在 service 层，路由仅转发；`_current_operator` / `_current_admin` / `_current_inspector` 从 token 解析身份，角色校验委托 `check_permission`（对应 BR-03）。
- **RBAC 权限**：准入角色在路由显式声明，管理员不自动放行——批次流转仅 operator、质检提交仅 inspector、档案与日志仅 admin（对应《需求规格说明书》表 8 权限矩阵、AGENTS.md 开发约束第 7 条）。
- **统一响应**：所有接口返回 `success` / `page_result` 封装的 `{code, message, data}`；异常由 `app.py` 全局捕获按映射表返回（对应 error_spec.md）。
- **越权留日志**：`check_permission` 拒绝时写 `forbidden_access` 日志（1003），前端隐藏入口仅辅助（对应 C-04）。
- **原始数据只读**：`monitor_bp` 不提供温湿度写入路由（对应 BR-05）。
- **权限口径演进**：授权增值模块按各自白名单鉴权——统计报表（51～53）全员只读、审计分析（54～56）与网关管理（67～68）仅管理员只读、通知增强（57～59）仅本人、维保工单（73/76 管理员+操作员只读，74/75/77 仅管理员增改与推送）；完整 100 接口清单见 `docs/api.md`。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改 HTTP 接口、路由、页面路由或鉴权白名单时加载本节与 `review/code-review.md` 第 3 节（L2）。

- **当前基线**：23 个业务蓝图、100 个 HTTP 接口（接口 1～100），与 `docs/api.md`、`docs/概要设计说明书.md` 表 5 逐项一致；`page_bp.py` 的 24 页面路由与 `quality_photo_bp.photo_static_bp` 静态资源不计入业务接口。
- **路由红线**：只做参数提取、鉴权、调用 service、封装响应；不写 SQL、不实现业务规则（BR-01～BR-05 均在 service 层）。
- **鉴权口径**：每个 `/api` 接口显式调用 `check_permission(allow_roles)`，管理员不自动放行；越权由公共权限层拦截并写日志；不开放温湿度写入路由。
- **响应与错误码**：统一 `success`/`page_result` 返回 `{code, message, data}`；异常交 `app.py` 全局处理，按 `HTTP_STATUS_MAP` 映射。
- **新增接口流程**：`*_bp.py` 声明蓝图 → `app.py` 注册 → 补 `docs/api.md` 第 5 章与表 1 → 补 `docs/概要设计说明书.md` 表 5 → 补集成测试与权限白名单测试。
- **评审与安全**：按需加载 `review/security-review-checklist.md` S-04/S-07；提交前 `python check_all.py` 6/6（1119 项 pytest 零回归）。
