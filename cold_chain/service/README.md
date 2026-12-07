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
- **遗留待办**：`config.validate_config` 校验逻辑、账号管理 service（列表/更新/重置）、溯源聚合服务待补齐（对应代码 TODO）。
