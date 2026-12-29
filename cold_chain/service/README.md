# service 业务规则模块

## 1. 模块职责

`service/` 是业务规则层（核心层），集中实现权限校验、滞环告警判定、质检备注校验、批次流转校验、阈值校验、日志写入与溯源数据聚合。按《概要设计说明书》2.2"规则单一实现原则"，同一业务逻辑仅在本层保留一种实现写法，避免多处实现行为不一致。

## 2. 目录内文件清单及作用

| 文件 | 对应模块 | 作用 |
| --- | --- | --- |
| `auth_service.py` | M1 认证 | 登录校验（带盐哈希）、token 校验、`check_permission` 角色拦截、越权写日志 |
| `archive_service.py` | M4 档案 | 冷库/车辆建档、阈值大小关系校验（L < H，epsilon 辅助） |
| `batch_service.py` | M5 批次 | 新建、入库、出库、批次状态流转校验 `validate_transfer` |
| `monitor_service.py` | M7 告警 | 滞环五分支判定、温湿度独立状态机、告警确认与筛选 |
| `quality_service.py` | M8 质检 | 备注强制校验、质检提交存档、当前结论查询 |
| `log_service.py` | M3 日志 | 统一日志写入与检索 |
| `__init__.py` | — | 包标识 |

## 3. 对外暴露的能力

- **认证与权限**：`login`、`verify_token`、`check_permission`、`hash_password` / `verify_password`。
- **滞环告警**：`evaluate_hysteresis(x, upper, lower, state, type, batch_no)` 返回 `NONE / TRIGGER / RELEASE`；`process_env_data` 温湿度各跑一套独立判定；`confirm_alarm` 原子确认；`list_alarms` 筛选。
- **档案与阈值**：`create_cold_storage` / `create_vehicle` 与 `validate_all_thresholds`，温度组、湿度组分别独立校验。
- **批次流转**：`validate_transfer` 按 `new → in_storage → in_transit` 单向校验；`inbound` / `outbound` 事务写入流转记录。
- **质检规则**：`validate_quality_remark` 实现 BR-02；`submit_quality_check` 校验通过后存档并写日志。
- **日志**：`write_log(operator, type, content, ip)` 供各业务模块统一调用。

## 4. 关键约束与核心规则

- **滞环判定（BR-01）**：正常态 `x > H` 触发、告警态 `x ≤ L` 解除、滞环区 `L < x ≤ H` 维持；返回枚举而非布尔；温度、湿度两套独立状态机互不干扰；阈值按批次阶段从档案表读取（仓储取冷库、转运取车辆）（对应 AGENTS.md 开发约束第 1、3、9 条）。
- **RBAC 权限（BR-03）**：`check_permission` 未登录 1002、角色不符 1003 并写越权日志；管理员不自动放行，准入由各接口显式声明；禁用账号持旧 token 按 1002 处理（对应 AGENTS.md 开发约束第 7 条）。
- **原子确认**：告警确认用带 `status='pending'` 条件的 UPDATE，按受影响行数判定，0 行抛 4004（对应 AGENTS.md 开发约束第 2 条）。
- **质检备注（BR-02）**：存在未处理告警且判合格时备注必填，否则 5001；不合格备注非强制；多次提交均存档，溯源取最新一条。
- **流转校验（BR-04）**：状态单向推进，不允许跳跃或回退；出库须绑定车辆档案。
- **阈值校验**：`L < H` 用 `upper - lower <= EPSILON` 判定，温度组与湿度组分别独立校验，不满足抛 3003（对应 AGENTS.md 开发约束第 3 条）。
- **日志单一入口**：各业务模块调用 `write_log`，不自行拼接日志格式（对应 NFR-10）。

### 4.1 已落地的授权增值模块服务

| 文件 | 模块 | 职责 |
| --- | --- | --- |
| `user_service.py` | M2 账号 | 账号列表/新增/更新/重置密码，禁止改自身角色 |
| `threshold_service.py` | M10 阈值模板 | 品类模板 CRUD、三级优先级（批次覆盖→品类模板→档案兜底）解析 |
| `env_service.py` | M6 温湿度 | 时序查询与看板数据 |
| `trace_service.py` | M9 溯源 | 按批次聚合五类数据 |
| `transport_service.py` | 运输路线 | 路线 CRUD 与状态流转 |
| `report_service.py` | M19 报告导出 | CSV 报表与质检报告 PDF（接口 43） |
| `trace_report_service.py` | 路线 C | 全链路溯源报告 PDF（接口 69） |
| `notification_service.py` | M16 通知增强 | 告警推送、本人通知、统计与一键已读、`push_calibration_due_notifications` 去重推送（FR-22） |
| `stat_service.py` | M14 统计报表 | 只读聚合概览/分组/趋势 |
| `audit_service.py` | M15 审计分析 | 只读聚合与异常检测 |
| `dict_service.py` / `config_service.py` | M17 字典与参数 | 只读展示与管理员维护 |
| `equipment_service.py` | M13 设备台账 | 档案维护、校准到期（`calibration_due`）、采集质量、按批次反查 |
| `maintenance_service.py` | M26 维保工单（FR-22） | 工单维护、完成联动设备、校准到期提醒推送 |
| `quality_photo_service.py` | M25 质检照片 | 类型/大小/安全文件名校验、落盘与元数据存档 |
| `quality_service.py` | M8 质检 | 备注强制、结论提交存档 |

## 5. 项目规约（工程规范）

**加载时机**：实现或修改业务规则（尤其是 BR-01～BR-05、FR-22 联动）时加载本节与 `review/code-review.md` 第 4 节。

- **规则单一实现**：同一业务规则只在 service 层保留一种写法，路由与数据访问层不得重复实现（`docs/概要设计说明书.md` 2.2）。
- **禁止红线**：滞环返回 `NONE/TRIGGER/RELEASE` 枚举；告警确认原子更新（0 行→4004）；质检合格且存在未处理告警时备注必填（5001）；不改批次三态、不开放原始数据写入口；阈值按三级优先级解析并逐字段标注来源。
- **异常口径**：统一抛 `common/exception.py` 中的 `BusinessError` 子类，错误码取自 `docs/error_spec.md`；越权由 `auth_service.check_permission` 写 `forbidden_access` 日志。
- **参数化**：所有 SQL 经 `model/` 层参数化执行，service 不直接拼 SQL（AGENTS.md 约束 10）。
- **文档同步**：规则/接口/字段变更同步 `docs/需求规格说明书.md`、`docs/概要设计说明书.md`、`docs/详细设计说明书.md`、`docs/test.md` 与 `skills/SKILL.md` 步骤 4。
- **评审与基线**：按需加载 `review/code-review.md` L3 与 `review/security-review-checklist.md`；改动后必须跑 `python check_all.py`，当前基线 1119 项 pytest 零回归。
