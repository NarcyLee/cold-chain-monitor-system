# model 数据访问模块

## 1. 模块职责

`model/` 是数据访问层（DAO），统一封装对 21 张数据表的 SQL 操作、连接管理与事务。上层（service）不得直接编写 SQL，必须经本层调用（对应《概要设计说明书》3.3 调用约定、BR-05 原始数据保护）。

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
| `quality_photo_model.py` | 质检照片元数据：存档与按批次/质检单查询（FR-21） |
| `log_model.py` | 操作日志：写入与分页检索，只追加不删除 |
| `notification_model.py` | 站内通知：按 user_id 隔离查询、已读标记、分类/优先级统计、去重与推送（FR-17/FR-22） |
| `threshold_template_model.py` | 品类阈值模板：唯一性校验、增删改查（FR-13） |
| `equipment_model.py` | 设备台账：档案 CRUD、校准到期、采集质量、按批次反查（FR-14） |
| `maintenance_order_model.py` | 维保工单：工单 CRUD、按设备/状态筛选（FR-22） |
| `stat_model.py` | 统计报表：只读聚合查询（FR-15） |
| `audit_model.py` | 操作日志审计：只读聚合与异常检测（FR-16） |
| `dict_model.py` | 数据字典：只读展示与维护（FR-18） |
| `config_model.py` | 系统参数配置：展示与维护（FR-18） |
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
- **统计与安全口径**：统计报表（FR-15）、审计分析（FR-16）均为只读参数化聚合，不新建表、不改业务状态；网关访问日志仅记录请求元数据，不记录请求体与 token（FR-19）。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改数据访问函数、SQL 语句或筛选条件时加载本节与 `review/code-review.md` 第 3 节（L2）。

- **单一职责**：本层只做参数化 SQL 与行→字典映射，不抛业务异常、不决定错误码；业务规则一律在 service 层。
- **参数化红线**：所有值以 `%s` 占位；动态 SET/WHERE 字段名来自白名单，不得拼接用户输入；禁止 f-string/`%` 格式化拼 SQL（AGENTS.md 约束 10）。
- **返回约定**：查询无记录返回 `None` 或空列表；写操作返回受影响行数，原子更新按行数让 service 判定。
- **新增方法规范**：以 `*_model.py` 命名；函数 `snake_case`；中文注释说明入参、返回与参数化依据；不跨层调用 service/route。
- **当前基线**：22 张表均有对应数据访问模块；`execute_query`/`execute_update`/`transaction` 为统一入口，共支撑 100 个接口。
- **评审与安全**：按需加载 `review/security-review-checklist.md` S-01；新增 SQL 需通过 `ruff --select S`（S608 复核常量拼接+参数化占位）；提交前 `python check_all.py` 6/6。
