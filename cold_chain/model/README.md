# model 数据访问模块

## 1. 模块职责

`model/` 是数据访问层（DAO），统一封装对 9 张数据表的 SQL 操作、连接管理与事务。上层（service）不得直接编写 SQL，必须经本层调用（对应《概要设计说明书》3.3 调用约定、BR-05 原始数据保护）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `db.py` | 数据库连接与统一 SQL 封装：`get_connection` / `execute_query` / `execute_update` / `transaction` |
| `user_model.py` | 用户账号：按用户名/主键查询、插入账号 |
| `archive_model.py` | 冷库与车辆档案：按编号/车牌查询、档案增删改、按批次阶段读取阈值组 |
| `batch_model.py` | 生鲜批次与流转记录：按编号/主键查询、新建批次、事务化流转写入 |
| `temp_model.py` | 温湿度时序数据：仿真批量写入、按批次/时间段查询、最新与最近记录 |
| `alert_model.py` | 告警记录：新增告警、按主键/类型查询、未处理告警判定、原子确认 |
| `quality_model.py` | 质检单：存档、分页查询、按批次取最新一条 |
| `log_model.py` | 操作日志：写入与分页检索，只追加不删除 |
| `__init__.py` | 包标识 |

## 3. 对外暴露的能力

- **连接与事务**：`execute_query` 查询、`execute_update` 写入（返回受影响行数，异常回滚）、`transaction(operations)` 多语句原子执行。
- **按业务实体的 CRUD**：各 `*_model.py` 提供对应表的查询与写入函数，供 service 层调用。
- **溯源数据入口**：`batch_model.get_batch_by_no`、`list_transfers`，`temp_model.get_recent_env`，`alert_model.get_latest_alarm`，`quality_model.get_latest_quality_check` 为按 `batch_no` 聚合的五类数据来源。

## 4. 关键约束与核心规则

- **参数化查询**：`db.py` 中所有 SQL 使用 `%s` 占位符与参数元组，禁止字符串拼接，避免 SQL 注入（对应 NFR-03、AGENTS.md 开发约束第 10 条）。
- **原子确认**：`alert_model.confirm_alarm` 使用 `UPDATE ... WHERE id=? AND status='pending'`，按受影响行数判定成功（0 行返回 4004）；严禁"先查后改"，避免竞态（对应 AGENTS.md 开发约束第 2 条）。
- **幂等兜底**：`t_env_data` 的 `(batch_no, recorded_at)` 联合唯一索引在数据库层兜底重复上报；仿真脚本写入前查询去重，两者共同保证幂等（对应 AGENTS.md 开发约束第 5 条）。
- **原始数据只读**：Web 端仅查询温湿度数据，不提供人工新增/修改入口；`source` 字段区分 `simulate` / `sensor`（对应 BR-05）。
- **质检取最新**：同一批次允许多次提交，`get_latest_quality_check` 按 `created_at DESC LIMIT 1` 取最新一条作为当前结论（对应 BR-02）。
- **遗留待办**：多个 `list_*` / `update_*` 函数仍为 TODO 桩（按 filters 构造 WHERE、按 fields 构造 SET）；账号启用/禁用与角色更新待补齐（对应代码 TODO）。
