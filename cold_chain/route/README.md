# route 应用层路由模块

## 1. 模块职责

`route/` 是应用层（表现层接口），由 6 个 Flask 蓝图组成，承担 25 个 HTTP 接口。路由层只做三件事：参数提取与格式校验、调用业务服务、按统一结构封装响应；**不实现业务规则**（对应《详细设计说明书》第 6 章、《概要设计说明书》2.4 分层架构）。

## 2. 目录内文件清单及作用

| 文件 | 对应模块 | 蓝图前缀 | 作用 |
| --- | --- | --- | --- |
| `auth_bp.py` | M1 认证 | `/api/auth` | 登录、登出 |
| `archive_bp.py` | M4 档案 | `/api` | 冷库/车辆档案列表与增删改（6 接口） |
| `batch_bp.py` | M5 批次、M9 溯源 | `/api` | 批次新建/入库/出库/详情/列表、溯源查询 |
| `monitor_bp.py` | M6 温湿度、M7 告警 | `/api` | 温湿度数据、实时看板、告警列表与确认 |
| `quality_bp.py` | M8 质检 | `/api` | 质检提交与查询 |
| `log_bp.py` | M3 日志 | `/api` | 操作日志检索（只读） |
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
- **遗留待办**：`batch_bp.trace`（溯源五类数据联查）、`monitor_bp.env_data` / `realtime`（看板数据）仍为 TODO 桩；`log_bp` 待补管理员权限校验（对应代码 TODO）。
