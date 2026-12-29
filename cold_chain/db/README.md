# db 数据库脚本模块

## 1. 模块职责

`db/` 存放数据库建表脚本，是数据层的物理定义，集中定义 21 张业务表的结构、字段类型、约束与索引。本模块只提供 DDL 建表脚本，不含任何业务逻辑代码；数据库访问由 `model/` 层封装，建表脚本由 `init_env.py` 在初始化阶段调用（对应《数据库设计文档》1.1 编写目的、《概要设计说明书》7.1 数据组织原则）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `schema.sql` | 22 张表的建表脚本：先 `DROP TABLE IF EXISTS` 再 `CREATE TABLE`，字符集 `utf8mb4`、引擎 InnoDB，支持重复执行 |

## 3. 对外暴露的能力

`schema.sql` 一次性创建以下 22 张表（按《数据库设计文档》表 2，完整清单以该文档与 `schema.sql` 为准）：

| 表名 | 中文名称 | 用途 |
| --- | --- | --- |
| `t_user` | 用户账号表 | 账号、密码哈希、角色与启用状态 |
| `t_operation_log` | 操作日志表 | 关键操作留痕，只读不可删除 |
| `t_cold_storage` | 冷库档案表 | 仓储段档案与温度、湿度双阈值 |
| `t_vehicle` | 冷链车辆档案表 | 转运段档案与温度、湿度双阈值 |
| `t_threshold_template` | 品类阈值模板表 | 品类预设阈值，供新建批次套用 |
| `t_batch` | 生鲜批次表 | 批次主表、当前状态与阈值覆盖/模板关联 |
| `t_transfer_record` | 流转记录表 | 入库、出库记录，出库绑定车辆 |
| `t_env_data` | 温湿度数据表 | 时序监测数据，仿真脚本写入 |
| `t_alarm` | 告警记录表 | 温度与湿度告警，按 `alarm_type` 区分 |
| `t_quality_check` | 质检单表 | 质检结论与备注 |
| `t_quality_photo` | 质检照片元数据表 | 质检照片落盘路径与元信息（FR-21） |
| `t_transport_route` | 运输路线表 | 运输路线与状态，绑定转运批次 |
| `t_notification` | 站内通知表 | 告警与校准提醒等站内通知 |
| `t_equipment` | 冷链设备台账表 | 采集设备档案、校准与维保（FR-14） |
| `t_maintenance_order` | 设备维保工单表 | 独立维保明细，完成时联动设备校准信息（FR-22） |
| `t_data_dict` | 数据字典表 | 枚举术语只读展示（FR-18） |
| `t_system_config` | 系统参数配置表 | 配置值展示与维护（FR-18） |
| `t_gateway_access_log` | API 网关访问日志表 | 网关前置拦截请求元数据（FR-19） |
| `t_enterprise` | 企业表 | 多租户根实体，企业名称唯一（FR-23） |
| `t_enterprise_invite` | 企业邀请码表 | 一次性邀请码，绑定企业、目标角色与有效期（FR-23） |
| `t_sms_code` | 模拟短信验证码表 | 课设内部模拟验证码，按手机号+场景绑定、一次性消耗（FR-24） |

初始化入口：`init_env.py` 读取配置后执行本脚本，并写入预设账号、冷库、车辆与批次基础数据。

## 4. 关键约束与核心规则

- **可重复执行**：采用 `DROP TABLE IF EXISTS` 后重建方式，支持重复执行；**执行前须确认连接的是演示库**，避免误删其他库数据（对应《数据库设计文档》1.2、NFR-05）。
- **字符集与引擎统一**：全部表使用 `utf8mb4` 字符集、InnoDB 引擎（对应《数据库设计文档》1.2）。
- **滞环双阈值字段**：`t_cold_storage` 与 `t_vehicle` 各配置温度组（`alarm_upper` / `hysteresis_lower`）与湿度组（`humidity_upper` / `humidity_lower`）共 4 个阈值字段，分别作为温度、湿度两套独立告警的判定参数来源（对应 BR-01）。
- **幂等唯一索引**：`t_env_data` 建立 `(batch_no, recorded_at)` 联合唯一索引 `uk_batch_time`，既支持按批次与时间段查询避免全表扫描，又作为仿真重复上报的数据库层兜底（对应 AGENTS.md 开发约束第 5 条、《数据库设计文档》2.2）。
- **告警类型与快照**：`t_alarm.alarm_type` 取 `temp` / `humidity` 区分两类告警；`trigger_value`、`threshold` 为触发瞬间的指标值与上限快照，修改档案阈值不影响历史告警；`idx_batch_type_status` 支持按批次、类型、状态筛选（对应 BR-01）。
- **幂等与状态约束**：`t_batch.batch_no` 全局唯一（`uk_batch_no`），是溯源联查主线；状态取 `new / in_storage / in_transit` 单向流转（对应 BR-04）。
- **只读与追加约束**：操作日志与告警记录只追加不删除，数据库层不提供删除语句；`t_quality_check` 允许多次提交，溯源后端按 `created_at` 取最新一条（对应 BR-02、BR-05）。
- **逻辑外键**：采用逻辑外键，不启用数据库外键约束（如 `t_transfer_record.vehicle_id` 逻辑关联 `t_vehicle.id`），由后端保证引用有效性，避免仿真批量导入与删表重建时的连锁约束错误（对应《数据库设计文档》3.2）。
- **无私有信息**：建表脚本不含本机连接地址、端口、账号等私有信息，全部抽离至配置文件（对应《数据库设计文档》1.2）。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改数据表、字段、索引、约束或初始化数据时加载本节与 `docs/数据库设计文档.md`。

- **当前基线**：共 **22 张表**，与 `docs/数据库设计文档.md` 表 2 一致；新增表须同步该文档字段设计、索引设计、建表 SQL 与数据字典。
- **DDL 规范**：`DROP TABLE IF EXISTS` 前置、`CREATE TABLE` 统一 `utf8mb4`/InnoDB、字段带 `COMMENT`、时间字段默认 `CURRENT_TIMESTAMP`；脚本可重复执行。
- **命名规范**：表 `t_` 前缀、字段与索引 `snake_case`、唯一索引 `uk_*`、普通索引 `idx_*`；逻辑外键不建物理外键约束。
- **保护红线**：不得修改 `t_env_data` 核心结构以容纳业务扩展；不新增原始数据人工写入入口；新增表不得破坏既有 22 张表与 100 个接口。
- **迁移口径**：因 alembic 基线 head 唯一（`test_alembic.py` 锁定），新增表通过 `schema.sql` 落地、不新增 revision；后续增量迁移须人工审核后执行。
- **评审与安全**：按需加载 `review/doc-consistency-checklist.md`（字段同步矩阵）与 `review/security-review-checklist.md` S-06/S-11；提交前 `python check_all.py` 6/6。
