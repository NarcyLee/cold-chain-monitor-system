# 面向中小生鲜企业的冷链两段溯源监测系统测试文档

## 1. 引言

### 1.1 编写目的

本文档依据《需求规格说明书》《概要设计说明书》《详细设计说明书》《数据库设计文档》与《接口文档 api.md》，设计系统的测试方案与测试用例，覆盖单元测试、接口测试、功能测试、专项边界测试与静态校验，并给出需求到用例的覆盖矩阵、缺陷记录格式与测试准出标准，作为测试执行与结果记录的依据。

本阶段完成测试设计与用例编写，用例表中的"实际结果"与"状态"列在测试执行阶段填写。测试执行须在编码与联调完成后进行，所有用例应在数分钟内跑完，失败时输出可定位到具体代码的信息。

### 1.2 测试依据

1. 《需求规格说明书》：FR-01～FR-13、BR-01～BR-05、NFR-01～NFR-11。
2. 《概要设计说明书》：模块划分、接口设计、核心规则实现策略。
3. 《详细设计说明书》：函数入参、返回、异常场景与核心算法伪代码。
4. 《数据库设计文档》：表结构、字段约束与枚举取值。
5. 《接口文档 api.md》：请求/响应格式、状态码与业务错误码。
6. 《实施计划 plan.md》：开发顺序与验收标准。

### 1.3 测试范围与约束

- **范围内**：Web 管理端 13 项（FR-01~FR-13）必做功能及已授权的 FR-14 冷链设备台账商业化增值模块、50 个接口、BR-01～BR-05 五类业务规则、温湿度仿真数据链路、静态校验。
- **范围外**：真实传感器硬件、大规模生产并发性能、对外 Web 服务。
- **约束**：温湿度原始数据仅由仿真脚本生成，测试中不得通过接口人工写入或修改；滞环判定仅使用经典自控继电滞环双阈值概念；固定随机种子保证数据可复现。

### 1.4 测试环境

测试环境按《部署说明》第 2～4 章的流程部署；仿真数据以固定种子 `seed=20261201` 复现，保证同一环境下的测试结果可重复。

**表 1 测试环境表**

| 项目 | 配置说明 |
| --- | --- |
| Python | 以 `requirements.txt` 中精确版本为准，使用 `venv` 虚拟环境 |
| 数据库 | 本地 MySQL 演示库，建表 SQL 支持重复执行；执行前确认目标库为演示库 |
| Web 服务 | Flask 服务由 `init_env` 脚本一键启动，仅本地或局域网访问 |
| 浏览器 | 支持现代浏览器的 Web 管理端 |
| 仿真数据 | 独立 Python 脚本按需生成，固定随机种子，不驻留、不对外服务 |
| 配置 | 数据库连接、采样参数、端口等全部读自配置文件，不硬编码 |
| 已固化参数 | 仿真固定随机种子 `seed=20261201`；采样间隔 `5s`；看板一次返回最近 `20` 条时序点，前端 `3s` 自动刷新（详见第 12 章） |

测试执行以固定种子 `20261201`、采样间隔 `5s` 为基准，所有仿真数据在相同配置下可复现；参数来源见《配置说明 config.md》表 2。

### 1.5 测试阈值基准

以下为测试所用参考阈值，与《配置说明 config.md》表 3 阈值默认值表一致，均为档案页面可修改的初始参考值，不作为系统固定常量；浮点比较统一以 `epsilon=1e-6` 辅助判断：

| 档案 | 温度上限 H_t | 温度滞环 L_t | 湿度上限 H_h | 湿度滞环 L_h |
| --- | --- | --- | --- | --- |
| 冷库（仓储段） | 8.00 ℃ | 6.00 ℃ | 85.00 % | 80.00 % |
| 车辆（转运段） | 10.00 ℃ | 7.00 ℃ | 85.00 % | 80.00 % |

品类阈值模板的阈值基准由测试前经接口 36 新增（如「叶菜类」温度 H=8.00/L=6.00、湿度 H=85.00/L=80.00），不作为固定常量。批次生效阈值按【批次覆盖 → 品类模板 → 档案兜底】三级优先级解析，测试时需分别构造三级来源的批次验证解析顺序与来源标注 `threshold_source`。

如测试前修改了档案、品类模板或批次覆盖阈值，须同步调整用例中的期望值，保证用例与数据一致。

## 2. 测试策略与分层

**表 2 测试分层表**

| 层次 | 测试对象 | 方法 | 重点 |
| --- | --- | --- | --- |
| 单元测试 | `evaluate_hysteresis`、`validate_quality_remark`、`validate_transfer`、`check_permission` 等纯函数 | 白盒，直接传入参数调用 | 五分支判定、边界值、异常分支 |
| 接口测试 | 50 个 HTTP 接口（含接口 35～39 阈值模板、接口 40～42 批次看板、接口 43 质检报告 PDF、接口 44～50 设备台账） | 黑盒，按 api.md 构造请求 | 状态码、错误码、响应字段、权限 |
| 功能测试 | 13 项 Web 必做功能（FR-01～FR-13） | 端到端，按业务流程操作 | 功能完整性与演示路径 |
| 专项边界测试 | 临界值、反复抖动、并发提交、越权访问 | 构造特殊数据与并发请求 | 鲁棒性、一致性、安全边界 |
| 静态校验 | Python 与前端源码 | 工具扫描 | 命名、格式、导入顺序、语法 |

**缺陷等级定义**：

| 等级 | 定义 | 处理要求 |
| --- | --- | --- |
| 阻断 | 核心功能不可用、数据错误或越权成功 | 立即修复并复测，未修复不得进入下一阶段 |
| 严重 | 规则判定错误、边界场景失败 | 本阶段内修复并复测 |
| 一般 | 提示不准确、非关键显示异常 | 记录并在交付前修复 |
| 轻微 | 样式、措辞类问题 | 可留存说明，不影响验收 |

## 3. 测试数据准备

**表 3 基础测试数据**

| 数据类型 | 内容 | 用途 |
| --- | --- | --- |
| 账号 | admin/admin（admin）、operator01（operator）、inspector01（inspector）、disabled01（禁用） | 权限与登录测试 |
| 冷库档案 | CS001，H_t=8.00、L_t=6.00、H_h=85.00、L_h=80.00 | 仓储段阈值来源 |
| 车辆档案 | V001（plate_no=沪A00001），H_t=10.00、L_t=7.00、H_h=85.00、L_h=80.00 | 转运段阈值来源 |
| 批次 | B20260001（在库）、B20260002（转运中）、B20260003（新建） | 流转、告警、质检、溯源测试 |
| 温湿度数据 | 由仿真脚本按固定种子生成，覆盖正常值与越限值 | 看板、曲线与告警判定 |
| 告警 | B20260001 预置一条 `temp`、`pending` 告警 | 质检备注规则测试 |
| 质检单 | B20260002 预置一条 `pass` 质检单 | 溯源取最新结论测试 |

测试执行顺序：静态校验 → 单元测试 → 接口测试 → 功能测试 → 专项边界测试 → 缺陷复测。

## 4. 单元测试用例

单元测试直接调用详细设计中的函数，不涉及 HTTP 与数据库。

### 4.1 滞环判定基础用例（BR-01）

温度阈值取 H_t=8.00、L_t=6.00；湿度阈值取 H_h=85.00、L_h=80.00。

**返回值约定**：`decision` 采用《详细设计说明书》5.1 定义的枚举 `NONE / TRIGGER / RELEASE`，函数返回该枚举值而非布尔值；单元测试按枚举比对，不得改写为 `True / False`。

**表 4 滞环判定单元测试用例表**

| 用例编号 | 函数 | 指标 | 当前状态 | 输入 x | H | L | 预期 decision | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-U01 | evaluate_hysteresis | 温度 | NORMAL | 5.00 | 8.00 | 6.00 | NONE | 未越限，维持正常 |
| TC-U02 | evaluate_hysteresis | 温度 | NORMAL | 9.00 | 8.00 | 6.00 | TRIGGER | 越上限，触发并新增 temp 告警 |
| TC-U03 | evaluate_hysteresis | 温度 | ALARM | 9.00 | 8.00 | 6.00 | NONE | 持续越限，不重复新增 |
| TC-U04 | evaluate_hysteresis | 温度 | ALARM | 7.00 | 8.00 | 6.00 | NONE | 落在滞环区，维持告警 |
| TC-U05 | evaluate_hysteresis | 温度 | ALARM | 5.00 | 8.00 | 6.00 | RELEASE | 回落至 L 以下，解除 |
| TC-U06 | evaluate_hysteresis | 湿度 | NORMAL | 80.00 | 85.00 | 80.00 | NONE | 未越限 |
| TC-U07 | evaluate_hysteresis | 湿度 | NORMAL | 86.00 | 85.00 | 80.00 | TRIGGER | 触发 humidity 告警 |
| TC-U08 | evaluate_hysteresis | 湿度 | ALARM | 83.00 | 85.00 | 80.00 | NONE | 滞环区维持 |
| TC-U09 | evaluate_hysteresis | 湿度 | ALARM | 80.00 | 85.00 | 80.00 | RELEASE | 等于 L，解除 |
| TC-U10 | evaluate_hysteresis | 温度 | NORMAL | 9.00 | 6.00 | 8.00 | 异常 3003 | H ≤ L，配置非法 |
| TC-U11 | evaluate_hysteresis | 温度 | NORMAL | "abc" | 8.00 | 6.00 | 异常 1001 | 非数值输入 |

### 4.2 其他规则单元测试

**表 5 其他规则单元测试用例表**

| 用例编号 | 函数 | 输入 | 预期结果 | 说明 |
| --- | --- | --- | --- | --- |
| TC-U12 | validate_quality_remark | 无未处理告警 + pass + remark 空 | 通过 | 备注非强制 |
| TC-U13 | validate_quality_remark | 有未处理告警 + pass + remark 空 | 异常 5001 | 备注强制 |
| TC-U14 | validate_quality_remark | 有未处理告警 + pass + remark "已复核" | 通过 | 备注非空 |
| TC-U15 | validate_quality_remark | 有未处理告警 + fail + remark 空 | 通过 | 不合格备注非强制 |
| TC-U16 | validate_quality_remark | result="unknown" | 异常 5002 | 结论非法 |
| TC-U17 | validate_transfer | new → in_storage | 通过 | 合法流转 |
| TC-U18 | validate_transfer | new → in_transit | 异常 3006 | 跳跃状态 |
| TC-U19 | validate_transfer | in_transit → in_storage | 异常 3006 | 回退状态 |
| TC-U20 | validate_transfer | in_storage → in_transit | 通过 | 合法流转 |
| TC-U21 | check_permission | token 为空 | 异常 1002 | 未登录 |
| TC-U22 | check_permission | operator 访问 admin 功能 | 异常 1003 + 写日志 | 越权 |
| TC-U23 | check_permission | 禁用账号 token | 异常 1002 | 账号禁用 |

## 5. 接口测试用例

按《接口文档 api.md》的错误码约定校验状态码与 `code` 字段。

**表 6 接口测试用例表**

| 用例编号 | 接口 | 角色 | 输入要点 | 预期状态码 / 错误码 | 说明 |
| --- | --- | --- | --- | --- | --- |
| TC-I01 | POST /api/auth/login | 公开 | 正确账号密码 | 200 / 0 | 返回 token 与用户信息 |
| TC-I02 | POST /api/auth/login | 公开 | 错误密码 | 401 / 2001 | 不区分账号不存在 |
| TC-I03 | POST /api/auth/login | 公开 | 禁用账号 | 401 / 2002 | 拒绝登录并写日志 |
| TC-I04 | POST /api/auth/logout | 已登录 | 携带有效 token | 200 / 0 | token 失效 |
| TC-I05 | GET /api/accounts | 管理员 | 默认分页 | 200 / 0 | 不返回 password_hash |
| TC-I06 | POST /api/accounts | 管理员 | 新账号 operator02 | 201 / 0 | 密码哈希存储 |
| TC-I07 | POST /api/accounts | 管理员 | 重复账号名 | 409 / 2004 | 唯一性校验 |
| TC-I08 | PUT /api/accounts/<id> | 管理员 | 修改自身 role | 422 / 2005 | 禁止改自身角色 |
| TC-I09 | PUT /api/accounts/<id> | 管理员 | 禁用 operator02 | 200 / 0 | 状态变更写日志 |
| TC-I10 | POST /api/accounts/<id>/reset-password | 管理员 | 新密码 | 200 / 0 | 哈希更新 |
| TC-I11 | GET /api/logs | 管理员 | 按操作人检索 | 200 / 0 | 按时间倒序 |
| TC-I12 | GET /api/logs | 管理员 | 非法时间格式 | 400 / 1001 | 参数校验 |
| TC-I13 | GET /api/cold-storages | 管理员 | 默认分页 | 200 / 0 | 档案列表 |
| TC-I14 | POST /api/cold-storages | 管理员 | 合法阈值组 | 201 / 0 | 写入档案 |
| TC-I15 | POST /api/cold-storages | 管理员 | L_t ≥ H_t | 422 / 3003 | 阈值关系校验 |
| TC-I16 | POST /api/cold-storages | 管理员 | 重复 code | 409 / 3001 | 唯一性校验 |
| TC-I17 | PUT /api/cold-storages/<id> | 管理员 | 修改湿度阈值 | 200 / 0 | 仅影响后续判定 |
| TC-I18 | GET /api/vehicles | 管理员 | 默认分页 | 200 / 0 | 车辆档案列表 |
| TC-I19 | POST /api/vehicles | 管理员 | 合法车辆档案 | 201 / 0 | 转运段阈值 |
| TC-I20 | POST /api/vehicles | 管理员 | 重复车牌 | 409 / 3002 | 唯一性校验 |
| TC-I21 | PUT /api/vehicles/<id> | 管理员 | H_h ≤ L_h | 422 / 3003 | 阈值关系校验 |
| TC-I22 | POST /api/batches | 操作员 | 新批次 B20260004 | 201 / 0 | 状态 new |
| TC-I23 | POST /api/batches | 操作员 | 重复 batch_no | 409 / 3004 | 唯一性校验 |
| TC-I24 | POST /api/batches/<id>/inbound | 操作员 | B20260004 入库 | 200 / 0 | 生成 inbound 流转 |
| TC-I25 | POST /api/batches/<id>/inbound | 操作员 | 已在库批次再次入库 | 422 / 3006 | 状态顺序校验 |
| TC-I26 | POST /api/batches/<id>/outbound | 操作员 | 绑定 V001 出库 | 200 / 0 | 生成 outbound 流转 |
| TC-I27 | POST /api/batches/<id>/outbound | 操作员 | vehicle_id 不存在 | 404 / 3007 | 车辆校验 |
| TC-I28 | GET /api/batches | 全员 | 按状态筛选 | 200 / 0 | 只读 |
| TC-I29 | GET /api/batches/<id> | 全员 | 存在批次 | 200 / 0 | 含流转记录 |
| TC-I30 | GET /api/batches/<id> | 全员 | 不存在批次 | 404 / 3005 | 空结果提示 |
| TC-I31 | GET /api/env-data | 全员 | 合法批次与时间段 | 200 / 0 | 按 recorded_at 排序 |
| TC-I32 | GET /api/env-data | 全员 | 缺少 batch_no | 400 / 1001 | 必填校验 |
| TC-I33 | GET /api/env-data | 全员 | start_time 晚于 end_time | 400 / 4002 | 时间段校验 |
| TC-I34 | GET /api/env-data | 全员 | 时间段无数据 | 200 / 0 | 空列表，非错误 |
| TC-I35 | GET /api/dashboard/realtime | 全员 | 指定批次 | 200 / 0 | latest/series/statistics |
| TC-I36 | GET /api/alarms | 全员 | 按 status=pending 筛选 | 200 / 0 | 含 alarm_type |
| TC-I37 | GET /api/alarms | 全员 | alarm_type=invalid | 400 / 4005 | 枚举校验 |
| TC-I38 | POST /api/alarms/<id>/confirm | 操作员 | pending 告警 | 200 / 0 | 状态置 confirmed，写日志 |
| TC-I39 | POST /api/alarms/<id>/confirm | 操作员 | 已确认告警 | 422 / 4004 | 重复确认 |
| TC-I40 | POST /api/alarms/<id>/confirm | 操作员 | 不存在的告警 | 404 / 4003 | 资源校验 |
| TC-I41 | POST /api/quality-checks | 质检员 | 有未处理告警 + pass + 空备注 | 422 / 5001 | 备注强制 |
| TC-I42 | POST /api/quality-checks | 质检员 | 同上 + 备注非空 | 201 / 0 | 允许提交 |
| TC-I43 | POST /api/quality-checks | 质检员 | fail + 空备注 | 201 / 0 | 不合格备注非强制 |
| TC-I44 | GET /api/quality-checks | 质检员/管理员 | 按批次查询 | 200 / 0 | 列表 |
| TC-I45 | GET /api/trace/<batch_no> | 全员 | 存在批次 | 200 / 0 | 五类数据齐全 |
| TC-I46 | GET /api/trace/<batch_no> | 全员 | 不存在批次 | 404 / 5004 | 空结果提示 |
| TC-I47 | GET /api/threshold-templates | 管理员 | 分页查询模板列表 | 200 / 0 | list + total |
| TC-I48 | GET /api/threshold-templates | 操作员 | 越权访问 | 403 / 1003 | 写越权日志 |
| TC-I49 | POST /api/threshold-templates | 管理员 | 合法品类模板 | 201 / 0 | 写入一次 |
| TC-I50 | POST /api/threshold-templates | 管理员 | 品类重复 | 409 / 3013 | 不写库 |
| TC-I51 | POST /api/threshold-templates | 管理员 | 阈值 L ≥ H | 422 / 3003 | 不写库 |
| TC-I52 | PUT /api/threshold-templates/<id> | 管理员 | 不存在模板 | 404 / 3012 | 资源校验 |
| TC-I53 | GET /api/batches/<batch_no>/thresholds | 全员 | 批次套用模板+覆盖 | 200 / 0 | 返回生效阈值与 threshold_source，逐字段标注来源 |
| TC-I54 | GET /api/batches/board/summary | 全员 | 状态分布统计 | 200 / 0 | 返回 total 与三态 items，缺失补零 |
| TC-I55 | GET /api/batches/board/list | 全员 | 状态/批次/品名/时间筛选分页 | 200 / 0 | 返回 list/total/page/page_size，复用批次列表查询 |
| TC-I56 | GET /api/batches/board/list | 全员 | status=archived 非法 | 400 / 1001 | 三态白名单校验，不触达 service |
| TC-I57 | GET /api/batches/board/timeline | 全员 | 存在批次/时间范围 | 200 / 0 | 按时间升序合并新建与流转事件，映射目标状态 |
| TC-I58 | GET /api/batches/board/timeline | 全员 | 不存在批次 | 404 / 3005 | 批次不存在校验 |
| TC-I59 | GET /api/batches/board/timeline | 全员 | 缺 batch_no | 400 / 1001 | 必填校验 |
| TC-I60 | GET /api/reports/quality/pdf | 管理员/操作员 | 存在批次导出 | 200 / 0 | 返回 application/pdf 流，含文件名、禁缓存 |
| TC-I61 | GET /api/reports/quality/pdf | 质检员 | 越权导出 | 403 / 1003 | 拦截并写越权日志 |
| TC-I62 | GET /api/reports/quality/pdf | 管理员/操作员 | 不存在批次 | 404 / 3005 | 批次不存在校验 |
| TC-I63 | GET /api/reports/quality/pdf | 管理员/操作员 | 缺 batch_no | 400 / 1001 | 必填校验 |
| TC-I64 | GET /api/equipment | 全员 | 分页与筛选 | 200 / 0 | list/total/page，全角色只读 |
| TC-I65 | POST /api/equipment | 管理员 | 合法设备 | 200 / 0 | 写入一次 |
| TC-I66 | POST /api/equipment | 管理员 | 编号重复 | 409 / 7002 | 不写库 |
| TC-I67 | POST /api/equipment | 质检员 | 越权新增 | 403 / 1003 | 拦截并写越权日志 |
| TC-I68 | PUT /api/equipment/<id> | 管理员 | 不存在设备 | 404 / 7001 | 资源校验 |
| TC-I69 | GET /api/equipment/calibration-due | 全员 | days_ahead=15 | 200 / 0 | 到期清单与逾期标记 |
| TC-I70 | GET /api/equipment/quality | 全员 | device_type=sensor | 200 / 0 | 采集质量统计 |
| TC-I71 | GET /api/equipment/by-batch/<batch_no> | 全员 | 存在批次 | 200 / 0 | 关联设备列表 |
| TC-I72 | GET /api/statistics/overview | 全员 | 带时间范围 | 200 / 0 | 概览核心指标，缺失补零 |
| TC-I73 | GET /api/statistics/group | 全员 | dimension=category | 200 / 0 | 按品类分组统计 |
| TC-I74 | GET /api/statistics/group | 全员 | dimension=非法 | 400 / 1001 | 维度白名单校验 |
| TC-I75 | GET /api/statistics/trend | 全员 | 带时间范围 | 200 / 0 | 批次新建日趋势 |
| TC-I76 | GET /api/audit/overview | 管理员 | 带时间范围 | 200 / 0 | 审计概览核心指标，无数据归零 |
| TC-I77 | GET /api/audit/group | 管理员 | dimension=operator | 200 / 0 | 按操作人分组统计 |
| TC-I78 | GET /api/audit/anomalies | 管理员 | 带时间范围 | 200 / 0 | 异常行为检测，按等级排序 |
| TC-I79 | GET /api/audit/group | 操作员/质检员 | 越权访问 | 403 / 1003 | 仅管理员可访问 |
| TC-I80 | GET /api/audit/group | 管理员 | dimension=非法 | 400 / 1001 | 维度白名单校验 |
| TC-I81 | GET /api/notifications/v2 | 全员 | category=alarm&priority=high | 200 / 0 | 增强列表含新字段 |
| TC-I82 | GET /api/notifications/v2 | 全员 | category=非法 | 400 / 1001 | 分类白名单校验 |
| TC-I83 | GET /api/notifications/stats | 全员 | 带 token | 200 / 0 | 本人统计，分类/优先级补零 |
| TC-I84 | PUT /api/notifications/read-all | 全员 | 带 token | 200 / 0 | 一键已读含 read_at |
| TC-I85 | GET /api/data-dicts | 全员 | 带筛选 | 200 / 0 | 字典列表分页 |
| TC-I86 | POST /api/data-dicts | 管理员 | 重复条目 | 409 / 8001 | 唯一键校验 |
| TC-I87 | PUT /api/data-dicts/<id> | 质检员 | 越权修改 | 403 / 1003 | 维护仅管理员 |
| TC-I88 | GET /api/system-configs | 全员 | 带筛选 | 200 / 0 | 参数列表分页 |
| TC-I89 | PUT /api/system-configs/<id> | 管理员 | 不存在参数 | 404 / 8002 | 资源校验 |
| TC-I90 | GET /api/gateway/status | 管理员 | 带 token | 200 / 0 | 网关状态概览 |
| TC-I91 | GET /api/gateway/access-logs | 管理员 | status_code=999 | 400 / 1001 | 状态码白名单 |

> 设备台账的自动化测试见 `cold_chain/tests/test_equipment.py`（14 例），覆盖 DTO 校验、编号唯一（7002）、设备不存在（7001）、校准到期逾期判定、按批次反查、三角色权限与参数透传；溯源联动见 `test_trace_service.py`（新增 equipment 字段断言）。

> 阈值模板与三级解析的自动化测试见 `cold_chain/tests/test_threshold_service.py`（15 个用例）与 `test_routes.py` 阈值路由用例，覆盖模板 CRUD、3012/3013/3003、三级优先级、混合来源非法与来源标注。
> 批次生命周期看板的自动化测试见 `cold_chain/tests/test_batch_board.py`（16 个用例），覆盖 model 聚合与时间过滤、service 三态补零与 3005、dto 状态白名单与时间校验、route 三接口参数解析与全角色只读放行。
> 质检报告 PDF 导出的自动化测试见 `cold_chain/tests/test_report_pdf.py`、`test_report_dto.py`、`test_report_route.py` 新增用例，覆盖 PDF 字节流（%PDF 头、内嵌 STSong 字体）、内存生成不落地、批次不存在 3005、必填 1001、质检员越权 1003。

> **接口集成测试**见 `cold_chain/tests/test_api_integration.py`（72 个用例），面向原有 50 个 `/api` 接口补齐路由层的异常、边界与权限场景：通过 Flask `test_client` 发真实 HTTP 请求，验证 20+ 业务错误码到 HTTP 状态的统一映射（如 1001/2001/2004/2005/3001~3013/4002/4004/4005/5001/5002/5004/6001/7001/7002）、各接口 `allow_roles` 角色白名单（管理员/操作员/质检员细粒度放行与拦截）、参数边界透传与全角色只读接口验证。另有元测试断言 50 接口全部注册、除登录外全部经鉴权拦截。该文件仅用 monkeypatch 隔离 service 与权限层，不连数据库、不签发 JWT。

> **统计报表中心（FR-15）** 的自动化测试见 `cold_chain/tests/test_statistics.py`（19 个用例），分层覆盖 model（参数化时间条件、COALESCE 归并、防注入）、service（三态/告警/质检缺失补零、合格率、浮点归一化、空数据归零）、dto（维度白名单 1001、时间复用报表口径 4002）、route（接口 51～53 三角色只读、维度分发、异常映射）。统计模块只读聚合现有表，不新建表、不改变业务状态；新增接口 51～53 与 P14 页面，原有 50 接口与核心业务规则不变。

> **操作日志审计分析（FR-16）** 的自动化测试见 `cold_chain/tests/test_audit.py`（22 个用例），分层覆盖 model（参数化时间条件、参数顺序、IN 占位符、防注入）、service（概览计数、小时补零、分组分发、异常分级与排序、阈值 3 与敏感类型传入、空数据归零）、dto（维度白名单 1001、时间复用报表口径 4002）、route（接口 54～56 仅管理员可访问、越权 1003、维度分发、时间归一化）。审计模块基于 t_operation_log 只读聚合，不改日志表结构与原有日志接口；新增接口 54～56 与 P15 页面，原有 50 接口与核心业务规则不变。

> **站内通知中心增强（FR-17）** 的自动化测试见 `cold_chain/tests/test_notification_enhanced.py`（23 个用例），分层覆盖 model（v2 列含新字段、user_id 强制隔离、新字段分流写入与原 7 参数兼容、mark_all_read 写 read_at、参数化分组）、service（统计补零、筛选透传、一键已读、推送归类 alarm/high）、dto（分类/优先级白名单 1001、is_read 复用原口径）、route（接口 57～59 三角色放行、本人隔离、过滤参数透传、统计忽略伪造 user_id）。通知只新增字段/接口/前端展示，原 t_notification 9 字段与原 4 通知接口行为不变；通知不支持物理删除、仅标记已读。另更新 `test_api_integration.py` 元测试断言（原 50 接口在册，总数只增不减）。

> **数据字典与参数配置（FR-18）** 的自动化测试见 `cold_chain/tests/test_dictionary_config.py`（23 个用例），分层覆盖 model（参数化 WHERE、类型/编码/分组筛选、唯一性查询、白名单更新）、service（必填校验、重复 8001、不存在 8002、白名单字段更新）、dto（启用状态白名单、筛选解析）、route（接口 60～66 查询三角色只读、维护仅管理员 1003、错误映射）。本模块新建 t_data_dict/t_system_config 两张表，字典仅术语展示、参数仅展示维护，不接入业务判定逻辑；不改变业务规则、原数据表与既有业务接口。另更新 `test_init_env.py` 的相关测试以适配独立预置函数与容错调用。

> **API 网关层（FR-19）** 的自动化测试见 `cold_chain/tests/test_gateway.py`（23 个用例），分层覆盖配置（fail-open 回退默认值、配置覆盖转换、黑名单解析）、core 纯函数（追踪 ID 生成/透传、IP 黑名单 9002、全局限流 1006、请求体 9001、安全响应头、访问日志只记元数据不含请求体）、service/model（状态汇总脱敏、访问日志分页与 OFFSET 服务端计算、参数化写入）、route（接口 67/68 仅管理员 1003、状态码白名单 1001）、middleware（前置/后置钩子仅对 /api 生效、IP 黑名单拦截 403、请求体超限 413、网关内部异常 fail-open 放行、总开关关闭完全透明）。网关仅新增前置拦截层与 2 个管理接口、1 张访问日志表，不改动任何现有业务接口与蓝图路由，不改变业务规则与原有业务表。

## 6. 专项边界测试

本章为本次重点补充的四类边界场景，覆盖临界值、反复抖动、并发提交与越权访问。

### 6.1 临界值测试

阈值边界遵循详细设计算法：`x > H` 才触发，`x ≤ L` 才解除，`L < x ≤ H` 为滞环区。

**浮点精度说明**：温湿度为小数，比较时不得直接使用 `==`；临界值判断允许极小误差 `epsilon=1e-6`。实现时以 epsilon 辅助相等边界判断，避免浮点表示误差（如 8.00 被表示为 7.999999999999999）导致误触发或误解除。TC-B01、B03、B05、B07、B09 重点验证该场景。

**表 7 临界值测试用例表**

| 用例编号 | 场景 | 当前状态 | 输入 | 预期结果 | 说明 |
| --- | --- | --- | --- | --- | --- |
| TC-B01 | 温度等于上限 | NORMAL | x=8.00，H=8.00 | NONE，不触发 | 严格大于才触发 |
| TC-B02 | 温度略高于上限 | NORMAL | x=8.01，H=8.00 | TRIGGER，新增 temp 告警 | 浮点边界 |
| TC-B03 | 温度高于 L 且等于 H | ALARM | x=8.00，H=8.00，L=6.00 | NONE，维持告警 | 滞环区上边界 |
| TC-B04 | 温度略高于 L | ALARM | x=6.01，L=6.00 | NONE，维持告警 | 滞环区下边界 |
| TC-B05 | 温度等于 L | ALARM | x=6.00，L=6.00 | RELEASE，解除 | 小于等于即解除 |
| TC-B06 | 温度低于 L | ALARM | x=5.99，L=6.00 | RELEASE，解除 | 滞环区外 |
| TC-B07 | 湿度等于上限 | NORMAL | x=85.00，H_h=85.00 | NONE，不触发 | 严格大于才触发 |
| TC-B08 | 湿度略高于上限 | NORMAL | x=85.01 | TRIGGER，新增 humidity 告警 | 浮点边界 |
| TC-B09 | 湿度等于 L_h | ALARM | x=80.00，L_h=80.00 | RELEASE，解除 | 独立判定 |
| TC-B10 | 湿度略高于 L_h | ALARM | x=80.01 | NONE，维持告警 | 滞环区 |
| TC-B11 | 配置 L_t = H_t | 创建档案 | H_t=8.00，L_t=8.00 | 拒绝，3003 | 配置边界 |
| TC-B12 | 配置 L_h > H_h | 创建档案 | H_h=80.00，L_h=85.00 | 拒绝，3003 | 配置边界 |
| TC-B13 | 温湿度同时等于各自上限 | NORMAL | t=8.00，h=85.00 | 均不触发 | 双指标同时处边界 |
| TC-B14 | 单指标越限 | NORMAL | t=9.00，h=80.00 | 仅触发 temp，humidity 不触发 | 两套逻辑独立性 |

### 6.2 反复抖动测试

模拟采集值在阈值附近连续波动，验证不会因小幅抖动产生告警风暴。

**表 8 反复抖动测试用例表**

| 用例编号 | 采集序列 | 预期过程 | 预期最终状态 |
| --- | --- | --- | --- |
| TC-J01 | 温度 [8.01, 7.99, 8.01, 7.99] | 首次 8.01 触发 1 条；7.99 落入滞环区不解除；后续 8.01 因已在告警态不新增 | 1 条 temp 告警，状态 ALARM |
| TC-J02 | 温度 [8.01, 6.01, 8.01, 6.01] | 全程在滞环区及以上往复，仅首次触发 | 1 条告警，未解除 |
| TC-J03 | 温度 [8.01, 5.99, 8.01, 5.99] | 触发→解除→再次触发→再次解除 | 共 2 条 temp 告警记录 |
| TC-J04 | 湿度 [85.01, 82.00, 85.01, 80.01] | 仅首次触发，后续在滞环区内不解除 | 1 条 humidity 告警 |
| TC-J05 | 温度 [8.01, 7.99] 与湿度 [86.00, 80.00] 交替 | 温度维持告警；湿度回落至 L_h 解除；两者互不干扰 | 温度 1 条 ALARM，湿度 1 条已解除 |
| TC-J06 | 温度在 H±0.05 高频波动 100 条 | 仅首次越限触发，全程无重复插入 | 告警记录数 = 1，无告警风暴 |

### 6.3 并发提交测试

验证并发场景下的唯一性、状态一致性与数据完整性。告警确认接口必须使用原子更新语句 `UPDATE t_alarm SET status='confirmed', confirmed_by=?, confirmed_at=? WHERE id=? AND status='pending'`，并按受影响行数判定：行数为 1 表示确认成功，为 0 表示已被其他请求确认，返回 4004。严禁"先查询状态再更新"的写法，该写法存在竞态窗口，并发下会导致重复确认成功。

**表 9 并发提交测试用例表**

| 用例编号 | 并发场景 | 预期结果 | 验证要点 |
| --- | --- | --- | --- |
| TC-C01 | 两个请求并发新建同一 batch_no | 1 个 201，另 1 个 409 / 3004 | 数据库唯一索引兜底 |
| TC-C02 | 两个操作员并发确认同一 pending 告警 | 1 个 200，另 1 个 422 / 4004 | 状态变更原子性 |
| TC-C03 | 多个质检员并发提交同一批次质检结果 | 全部 201，均存档；溯源取 created_at 最新一条 | 允许多次提交 |
| TC-C04 | 仿真脚本并发写入两个批次的温湿度数据 | 两批数据均完整写入，无丢失、无串批 | 按 batch_no 隔离 |
| TC-C05 | 并发读取看板与仿真写入同时进行 | 查询不报错，返回一致的数据快照 | 只读查询不阻塞写入 |
| TC-C06 | 并发修改档案阈值与告警判定读取 | 判定读取到某一时刻完整的阈值组，不出现温度用新值、湿度用旧值的混用 | 配置读取一致性 |
| TC-C07 | 同一批次并发入库与出库请求 | 仅符合状态顺序的一个成功，另一个 3006 | 流转状态校验 |

### 6.4 越权访问测试

验证三类角色交叉访问均被后端拦截，且越权行为留日志。

**表 10 越权访问测试用例表**

| 用例编号 | 访问场景 | 预期状态码 / 错误码 | 日志要求 |
| --- | --- | --- | --- |
| TC-P01 | 未登录访问 GET /api/accounts | 401 / 1002 | 记录拦截 |
| TC-P02 | 操作员访问 POST /api/accounts | 403 / 1003 | 写越权日志 |
| TC-P03 | 质检员访问 POST /api/alarms/<id>/confirm | 403 / 1003 | 写越权日志 |
| TC-P04 | 质检员访问 POST /api/batches | 403 / 3008 | 写越权日志 |
| TC-P05 | 操作员访问 POST /api/quality-checks | 403 / 5005 | 写越权日志 |
| TC-P06 | 管理员访问 POST /api/quality-checks | 403 / 5005 | 写越权日志（只读） |
| TC-P07 | 操作员访问 GET /api/logs | 403 / 1003 | 写越权日志 |
| TC-P08 | 质检员访问 PUT /api/cold-storages/<id> | 403 / 1003 | 写越权日志 |
| TC-P09 | 操作员连续 3 次访问日志接口 | 3 次均拦截，日志新增 3 条 | 越权留痕可核查 |
| TC-P10 | 禁用账号持旧 token 访问受保护接口 | 401 / 1002 | 记录拦截 |

## 7. 功能测试用例

按 9 项 Web 必做功能设计端到端用例，验证演示路径完整。

**表 11 功能测试用例表**

| 用例编号 | 需求 | 操作路径 | 预期结果 |
| --- | --- | --- | --- |
| TC-F01 | FR-01 | 分别用三类账号登录；未登录访问批次页 | 登录成功并跳转对应视图；未登录被拦截 |
| TC-F02 | FR-02 | 管理员新增账号、分配角色、禁用、重置密码 | 操作生效并写日志；改自身角色被拒 |
| TC-F03 | FR-03 | 触发登录与批次操作后检索日志 | 日志含操作人、时间、类型、内容、IP；支持检索；无删除入口 |
| TC-F04 | FR-04 | 维护冷库与车辆档案及两套阈值 | 两套阈值独立保存；L ≥ H 被拒；变更影响后续判定 |
| TC-F05 | FR-05 | 新建批次→入库→出库绑定车辆 | 状态按顺序推进；流转记录持久保存；质检员无法修改 |
| TC-F06 | FR-06 | 运行仿真脚本生成数据；查看实时看板与历史曲线 | 曲线按批次与时间段展示；无人工写入入口 |
| TC-F07 | FR-07 | 构造温度与湿度越限；确认告警 | 两类告警独立触发并标记类型；状态可确认；支持筛选 |
| TC-F08 | FR-08 | 对有未处理告警批次判合格且不填备注 | 拒绝提交；填备注后通过；质检单可查询 |
| TC-F09 | FR-09 | 输入批次编号执行溯源 | 展示基础信息、流转、温湿度、告警、质检五类数据 |
| TC-F10 | FR-13 | 新建品类模板→新建批次套用模板并填覆盖字段→查询批次生效阈值 | 模板品类唯一；批次按三级优先级解析；来源徽标正确；重复品类 3013、不存在 3012 |
| TC-F11 | FR-05 | 查看生命周期看板→筛选批次→查看状态时间线→跳转溯源与操作日志 | 三态分布与饼图正确；筛选分页正常；时间线按时间升序；溯源联动携带批次编号；操作日志入口仅管理员可见；三态不变、无新流转写入 |
| TC-F12 | FR-11 | 管理员导出某批次质检报告 PDF；切换质检员验证无导出入口且接口被拒 | PDF 含批次信息/质检单/告警概况；内存生成不落地；质检员 1003；批次不存在 3005 |
| TC-F13 | FR-14 | 管理员新增设备并绑定批次→查看校准到期→查看采集质量→在溯源页查看关联设备 | 编号唯一（7002）；校准到期与逾期标记正确；质量统计样本数正确；溯源附 equipment 字段；非管理员无维护入口且接口 1003 |

## 8. 静态校验

**表 12 静态校验用例表**

| 用例编号 | 检查项 | 工具 / 方式 | 预期结果 | 实际结果 |
| --- | --- | --- | --- | --- |
| TC-S01 | Python 代码规范 | ruff | 无阻断性错误 | 待执行 |
| TC-S02 | Python 格式一致性 | black --check | 全部文件通过 | 待执行 |
| TC-S03 | Python 导入顺序 | isort --check-only | 全部文件通过 | 待执行 |
| TC-S04 | 前端脚本规范 | ESLint | 无阻断性错误 | 待执行 |
| TC-S05 | HTML 规范 | htmlhint | 无阻断性错误 | 待执行 |
| TC-S06 | 一键汇总脚本 | `python check_all.py --no-color` | 一次性输出全部检查结论，阻断项清零，退出码 0 | 通过（6/6，退出码 0） |
| TC-S07 | 测试覆盖率 | `python coverage_report.py` | 生成 term-missing 明细、XML 与 HTML 报告，覆盖率达标 | 通过（覆盖率约 87%，785 passed；沙箱 safe-delete 拦截 coverage 临时文件清理，报告生成偶发受阻，pytest 本身全通过） |

> 一键汇总脚本 `check_all.py` 位于仓库根目录，顺序执行 TC-S01～TC-S05 及 pytest（当前 785 项，含接口集成测试 72 项、统计报表 19 项、审计分析 22 项、通知增强 23 项、字典与配置 23 项、API 网关 23 项、属性测试 9 项、溯源报告 12 项、指标埋点 11 项、结构化日志 11 项、数据迁移 10 项、部署配置 10 项），逐项输出 PASS/FAIL 与耗时，失败项打印末尾 20 行输出便于定位；退出码 0 表示全部通过、1 表示存在失败。支持 `--only`（单项）、`--skip`（跳过）、`--list`（列举）、`--no-color`（禁用彩色，便于截图与写日志）。

> 覆盖率脚本 `coverage_report.py` 基于 pytest-cov（依赖见 `cold_chain/requirements.txt`），统计范围与排除规则见 `pyproject.toml` 的 `[tool.coverage.*]`：以 `cold_chain/` 为统计根，排除 venv、tests 与缓存。默认生成三种交付物——终端 `term-missing` 明细（逐文件显示未覆盖行号）、`coverage.xml`（机器可读）、`htmlcov/index.html`（可截图的可视化报告）。`--fail-under 80` 可作质量门禁（低于阈值退出码 1）。当前实测：**总覆盖率 87.30%（2772 语句行 / 534 分支，未覆盖 302 行）**。

## 8.1 端到端测试（E2E）

采用轻量 mock 后端方案，不启动真实 Flask 服务、不连接 MySQL：Playwright 通过 `page.route` 拦截页面与 `/api` 请求，加载真实前端 HTML/JS/CSS，后端由 `e2e/mock-backend.mjs` 以可变状态模拟。`e2e/render-templates.mjs` 先把 Jinja2 模板渲染成静态 HTML（项目模板仅含 extends/block/url_for，无 if/for），使浏览器无需 Flask 即可加载页面。

**表 12-1 端到端测试用例表**

| 用例编号 | 链路/场景 | 关键操作 | 预期结果 | 实际结果 |
| --- | --- | --- | --- | --- |
| TC-E01 | 全链路闭环 | 登录→建批次→入库→出库→告警确认→质检提交→溯源查询 | 7 步全部成功，前端真实调用对应 API，状态随流转改变 | 通过（4.2s） |
| TC-E02 | 质检备注强制（BR-02） | 有未处理告警判合格且备注为空 | 页面提示“必须填写备注”，质检单未新增 | 通过（0.4s） |
| TC-E03 | 登录失败 | 错误密码提交 | 停留登录页，显示 2001 错误消息 | 通过（0.3s） |

运行方式：`npm run e2e`（自动先渲染模板再执行用例）；首次需 `npx playwright install chromium` 下载浏览器内核。运行包装器 `e2e/run-e2e.mjs` 解析用例输出，3 项全通过时以退出码 0 结束，供答辩演示与门禁判定。测试文件 `e2e/full-flow.spec.mjs`，依赖 `playwright.config.mjs`。

## 8.2 前端工具单元测试（Web 功能深化）

Web 功能深化新增通用表格增强工具 `static/js/table-enhance.js`（本地排序、本页搜索、CSV 导出），纯前端实现、不调用任何后端接口、不改变业务数据。前端单测用 Node 内置 `node:test`（无需额外依赖），通过 `vm` 沙箱加载脚本、注入无 `document` 的 fake window，使 DOM 逻辑跳过、只验证纯函数。

**表 12-2 前端工具测试用例表**

| 用例编号 | 被测函数 | 场景 | 预期结果 | 实际结果 |
| --- | --- | --- | --- | --- |
| TC-W01 | 模块导出 | 加载脚本 | 导出 7 个函数 | 通过 |
| TC-W02 | escapeCsv | 普通值/空值/逗号/引号/换行 | 按 CSV 规则转义 | 通过 |
| TC-W03 | sortRows | 按列升/降序 | 正确排序且原数组不变 | 通过 |
| TC-W04 | sortRows | 数值列 | 按数字而非字符串比较 | 通过 |
| TC-W05 | sortRows | 相等值 | 稳定保持原顺序 | 通过 |
| TC-W06 | filterRows | 关键字匹配任意单元格 | 不区分大小写、空关键字返回全部 | 通过 |
| TC-W07 | filterRows | 大小写与空格归一化 | 正确匹配 | 通过 |
| TC-W08 | toCsv | 有/无表头 | 正确生成 CRLF 文本 | 通过 |
| TC-W09 | toCsv | 特殊字符 | 正确转义 | 通过 |
| TC-W10 | 组合 | 过滤→排序→导出 | 端到端结果一致 | 通过 |

运行方式：`npm run test:web`（即 `node --test web-tests/*.test.js`），10 项全通过、退出码 0。测试文件 `web-tests/table-enhance.test.js`。该工具已接入批次管理、告警管理、设备台账、API 网关 4 个列表页（通过 `<table data-table-enhance>` 声明启用）；顺带修复 `gateway.html` 误用 `{% block scripts %}` 导致 `window.App.initLayout()` 未执行的问题，改为 `{% block page_scripts %}`，不影响任何业务接口与数据。

## 8.3 性能压测（Locust）

`loadtest/` 为独立压测目录，目标为**真实本地 Flask 服务 + MySQL**，与 monkeypatch 隔离的功能测试互补；只新增脚本与依赖配置，不修改任何业务代码、数据表与现有 100 个接口。依赖精确版本 `locust==2.32.10`（`loadtest/requirements-loadtest.txt`），与生产依赖分离。

**表 12-3 压测场景表**

| 场景 | 接口 | 权重 | 类型 |
| --- | --- | --- | --- |
| 看板概览 | GET /api/batches/board/summary | 5 | 只读 |
| 看板列表 | GET /api/batches/board/list | 5 | 只读 |
| 告警列表 | GET /api/alarms | 4 | 只读 |
| 温湿度查询 | GET /api/env-data | 3 | 只读 |
| 经营概览 | GET /api/statistics/overview | 3 | 只读 |
| 设备台账 | GET /api/equipment | 2 | 只读 |
| 未读通知 | GET /api/notifications/unread-count | 2 | 只读 |
| 批次溯源 | GET /api/trace/<batch_no> | 1 | 只读 |
| 告警确认 | POST /api/alarms/<id>/confirm | 1 | 写（默认关闭） |

**验证结果**：`py_compile` 通过；ruff/black/isort 三项通过；`locust --list` 成功加载 `ColdChainReadOnlyUser`；9 个任务权重和 26（按 `@task(N)` 展开）；告警确认默认关闭（`LOCUST_ENABLE_ALARM_CONFIRM=false`）。

**运行与污染控制**：登录仅在虚拟用户 `on_start` 执行一次，并对 1006 限流做有限重试；写操作仅告警确认一个且默认关闭，开启后针对已存在 pending 告警原子确认（重复确认 4004 无副作用），不新建批次/不提交质检/不改档案。压测前须调大 `config.ini` 的 `login_max_attempts`（大于并发用户数），否则登录被限流。运行方式与结果指标解读见 `loadtest/README.md`。**真实压测需先启动 Flask 与 MySQL，本项交付为脚本与说明，未在项目仓库内启动服务或执行压测。**

## 8.4 属性测试（hypothesis）

新增 `cold_chain/tests/test_property_based.py`（9 个属性测试），用 hypothesis 对核心算法做随机组合验证，弥补单元测试枚举用例的覆盖盲区。依赖精确版本 `hypothesis==6.112.0`（写入 `cold_chain/requirements.txt`，CI 可复现安装）。每个属性默认 100 个随机样例，关闭 deadline，monkeypatch 隔离告警写库与通知推送，不连数据库、不修改任何业务代码/数据表/68 接口。

**表 12-4 属性测试不变量表**

| 用例 | 被测对象 | 验证的不变量 |
| --- | --- | --- |
| TC-P01 | 滞环判定 | 任意合法输入下决策必为 NONE/TRIGGER/RELEASE 之一 |
| TC-P02 | 滞环判定 | 正常态永不 RELEASE，触发时记录字段正确 |
| TC-P03 | 滞环判定 | 告警态永不 TRIGGER，RELEASE 仅当 x<=L+ε |
| TC-P04 | 浮点边界 | ε 邻域严格比较：upper+ε/2 不触发、upper+2ε 触发、lower+ε/2 解除 |
| TC-P05 | 单调性 | 正常态触发对 x 单调不减 |
| TC-P06 | 异常边界 | 阈值差<=ε（含上下颠倒）恒抛 3003 |
| TC-P07 | 极值 | 大数量级浮点输入不崩溃、返回合法决策 |
| TC-P08 | 乱序输入 | 同一 x 序列重复判定结果一致（确定性、无副作用） |
| TC-P09 | 阈值优先级 | 每字段按 batch 覆盖>模板>档案取值，来源标注正确 |

运行方式：随 `python -m pytest` 全量执行（当前 785 项全通过），也可单独 `pytest cold_chain/tests/test_property_based.py -q`（9 passed）。属性测试以随机采样发现手写用例遗漏的临界组合，与既有确定性单元测试互补。

## 8.5 全链路溯源报告 PDF（路线 C）

新增 `cold_chain/tests/test_trace_report.py`（12 项），验证接口 69 全链路溯源报告 PDF：分层覆盖 service（PDF 字节流 `%PDF` 头、STSong 中文字体、ASCII 文件名、批次不存在 5004、批次编号缺失 1001、导出写操作日志）与 route（接口 69 响应头 `application/pdf` + 下载文件名 + `no-store`、管理员+操作员白名单、质检员 1003、参数透传、接口 43 仍独立注册）。复用现有 22 张表不建新表，不改动接口 43 质检报告行为。OCR 无关；报告含批次/流转/温湿度/告警/质检/设备六类数据，每类明细上限 200 条、长文本折行、自动翻页。

## 8.6 Prometheus 指标埋点（路线 B-1）

新增 `cold_chain/metrics/` 包与 `cold_chain/tests/test_metrics.py`（11 项），非侵入式埋点：不改动 100 个业务接口、22 张表与业务规则，仅通过 `init_metrics(app)` 注入 before/after/teardown 钩子与 `/metrics` 运维端点（非 `/api` 前缀，不计入业务接口）。四类指标：`coldchain_http_requests_total`（method/endpoint/status）、`coldchain_http_request_duration_seconds`（method/endpoint）、`coldchain_http_requests_in_flight`、`coldchain_business_errors_total`（error_code）。测试覆盖：指标定义/标签/文本导出、埋点函数 fail-open、钩子计数平衡、`/metrics` 端点、埋点异常不阻断业务。依赖 `prometheus_client==0.21.1`（精确版本，写入 `cold_chain/requirements.txt`）。prometheus_client 缺失时降级为 no-op，绝不阻断业务。

## 8.7 结构化日志（路线 B-2）

新增 `cold_chain/logging_config/` 包与 `cold_chain/tests/test_struct_logging.py`（11 项），非侵入式结构化日志：不改动 100 个业务接口、22 张表与业务规则，也不改动任何现有 `logging.*` 调用点，仅通过 `init_structured_logging(app)` 替换根 logger 的 handler 实现全局 JSON 化。`JsonFormatter` 输出单行 JSON（time/level/logger/message/request_id，ERROR 含 exception 栈），`RequestIdFilter` 从网关绑定的请求 ID（共享 `gateway.constants.G_REQUEST_ID`）注入链路标识；分级落盘用 5 个 RotatingFileHandler（debug/info/warning/error/critical，单文件 5MB / 备份 3 份）。测试覆盖：JSON 字段、请求 ID 绑定、异常栈、无请求上下文降级、Formatter/Filter fail-open、分级 handler 挂载、幂等初始化、bad path 降级。结构化日志与业务操作日志（t_operation_log）是两条独立链路，互不干扰；本模块不写数据库。任何日志组件异常一律降级，绝不阻断业务（fail-open）。

## 8.8 Alembic 数据迁移基线（路线 B-3）

新增 `cold_chain/alembic.ini`、`cold_chain/migrations/`（env.py、script.py.mako、versions/000000000001_baseline.py、README.md）与 `cold_chain/tests/test_alembic.py`（10 项），建立数据库版本管理能力，**不修改现有 21 张业务表结构**：基线 revision 的 `upgrade()`/`downgrade()` 均为 no-op（不执行任何 DDL），`target_metadata = None` 避免 autogenerate 误生成改动业务表的迁移；已有库用 `alembic stamp head` 标记基线。连接串不硬编码——`env.py` 从 `config.get_database_config()` 动态构造，敏感信息仍走 config.ini；版本表独立（`alembic_version`），不触碰业务表。fail-open：迁移工具不接入 app.py 启动流程，仅显式运行 alembic 命令时执行，配置缺失报清晰错误不静默连错库。测试覆盖：ini 配置无硬编码连接串、基线 head 唯一、upgrade/downgrade no-op 不产 DDL、DSN 动态构造、配置异常 fail-open。依赖 `alembic==1.14.1`（精确版本）。验证：`alembic heads` 输出 `000000000001 (head)`，schema 仍 22 张表、业务接口仍 100。

## 8.9 Docker Compose 部署配置（路线 B-4）

新增 `Dockerfile`、`docker-compose.yml`、`.dockerignore`、`.env.example`、`cold_chain/config/config.ini.docker.example`、`docs/部署说明-docker.md` 与 `cold_chain/tests/test_docker_deploy.py`（10 项），编排 **Flask Web + MySQL** 容器，全部为新增部署配置，**不侵入业务代码/表/接口**（app.py 无 docker 引用、schema 仍 16 表、业务 API 仍 69）。设计要点：Dockerfile 用 python:3.11-slim 装 requirements + 复制 cold_chain 源码，用 docker 模板生成容器 config.ini，敏感值不进镜像；compose 编排 mysql(8.0) + web 两服务，含健康检查、数据卷、bridge 网络，`depends_on` 等待数据库 healthy；敏感值（PASSWORD/TOKEN_SECRET/FLASK_HOST）经 `.env` 环境变量注入，利用项目 `config.py` 的 `os.getenv(key.upper())` 覆盖机制，不改一行业务代码。测试覆盖：Dockerfile 关键指令/密钥不入库、compose 两服务+环境变量注入+健康检查、dockerignore 排除敏感项、env 模板、配置覆盖机制实测。验证：YAML 解析通过、环境变量覆盖机制实测通过（PASSWORD/TOKEN_SECRET/FLASK_HOST 生效）。部署步骤见 `docs/部署说明-docker.md`。

## 8.10 质检照片上传（路线 A-3）

新增 `cold_chain/tests/test_quality_photo.py`（15 项），验证接口 71 上传（仅 inspector）/72 查询（inspector+admin）：分层覆盖 dto（批次编号必填、check_id 可选正整数）、service（扩展名白名单 5006、大小上限 5007、批次不存在 3005、安全文件名 uuid 不含原始路径、落盘+元数据存档、查询条件透传、照片不存在 5008）、route（接口 71 multipart 上传成功且权限白名单仅 inspector、5006 映射 400、接口 72 查询白名单 inspector+admin 与分页透传、service 抛 1001 的统一映射）。新增 t_quality_photo 表（schema.sql 落地，不新增 alembic revision 以保留基线 head 唯一）、错误码 5006～5008、上传配置 `get_upload_config()`（默认 1MB 上限小于网关 2MB）。全程 monkeypatch model 层与配置，不连库、不写真文件、不签发 JWT；不改变质检结论、三态与现有质检接口。

## 8.11 前端照片上传工具（路线 A-3）

新增 `web-tests/photo.test.js`（5 例），Node 内置 `node:test` + vm 沙箱加载 ESM 模块 `uniapp/utils/photo.js`（去掉 export 关键字），验证 buildPhotoForm（batch_no 必带、check_id 有值才带）、fileExt 大小写归一、isSupportedExt 白名单（含对 `in` 判数组索引 bug 的修正）、photoUrl 仅取末段文件名防路径穿越，以及端到端组合。`uniapp/utils/request.js` 新增 `upload` 封装（uni.uploadFile + Bearer token + code 分流 + 字符串响应 JSON 解析）。前端单测累计 57 例（表格增强 10 + 扫码 11 + 离线队列 17 + 离线存储 14 + 照片 5）。

## 8.12 校准提醒与设备维保工单（FR-22，授权增值模块）

新增 `cold_chain/tests/test_maintenance.py`（34 项），验证接口 73～77（维保申请 + 维保结果合一）：分层覆盖 dto（申请必填/限长且忽略客户端维保结果与状态字段、审核办结必填维保时间/维保人/维保内容/维保结果/下次校准时间与时间归一化 4002、驳回必填审核意见、查询筛选枚举）、service（设备存在性 7001、申请落库固定待审核且申请人为当前账号、不联动设备、工单不存在 7003、非待审核状态不可审核 7004、办结联动回写设备校准信息并写日志、时间先后 7005、驳回不联动设备、校准到期提醒推送携带 system/high 分类与 alarm_id=0/batch_no 占位并按接收人+标题+内容去重、无到期设备推送 0 条）、route（列表/详情放行管理员+操作员且排除质检员、提交申请放行操作员+管理员系、审核与推送仅管理员、days_ahead 透传、详情不存在 7003、7005 按统一映射返回 422）。新增 `t_maintenance_order` 表（schema.sql 落地，不新增 alembic revision）、错误码 7003～7005、页面 P18 与导航项。全程 monkeypatch model 层与日志写入，不连库、不写真文件；保留接口 48 `calibration_due` 到期逻辑，不改变批次三态、滞环判定与质检备注强制规则。

## 8.13 企业多租户、邀请码与个人中心（FR-23）

新增 `cold_chain/tests/test_tenant.py`（52 项），验证接口 78～88 与租户隔离：
1. DTO：企业注册必填/电话格式、邀请码目标角色仅 operator/inspector（2006）、有效期 1~720、员工注册必须携带邀请码、成员修改白名单、昵称必填；
2. service：企业名称唯一（9101）、注册自动生成企业超级管理员账号（角色 enterprise_admin，密码带盐哈希）、邀请码生成（需绑定企业 9108）、邀请码无效/过期/已使用（9103/9104/9105）、并发消耗 0 行（9105）、员工注册归属企业与目标角色（无邀请码/无企业名 1001、企业名与邀请码所属企业不一致 9111 且不消耗邀请码）、成员跨企业 9109、禁止改自身角色 2005、昵称修改、头像类型白名单（9106）/大小上限（9107）/uuid 安全落盘/默认头像；
3. model：租户上下文非空时批次、告警、质检、设备、维保工单、路线、通知、用户、统计查询与更新自动追加 `enterprise_id` 过滤，插入自动携带企业归属；上下文为空（历史老账号）SQL 与改造前一致；
4. 权限：check_permission 认证通过写入租户上下文（老账号为空），企业超级管理员在含 ROLE_ADMIN 的准入接口放行且不自动获得质检员专属权限；
5. route：企业注册/员工注册公开访问，企业信息/邀请码/成员管理仅 enterprise_admin，个人中心始终操作 token 对应用户本人，错误码按统一映射返回（如企业重复 409/9101）。

新增 `t_enterprise`、`t_enterprise_invite` 两张表（schema.sql 共 21 张表），`t_user` 增加 `enterprise_id/nickname/avatar`，全部业务表增加 `enterprise_id` 字段与索引；错误码 9101～9111；页面 P19～P22。全程 monkeypatch 数据访问与日志，不连数据库；原有 886 条 pytest 基线全部通过（合计 931 条）。

## 8.14 个人中心企业展示、手机号验证码登录与负责人首次登录强制修改（FR-24）

新增 `cold_chain/tests/test_sms_auth.py`（45 项），验证接口 89～93：
1. DTO：11 位大陆手机号格式（9201，空值同样 9201）、6 位验证码、验证码场景白名单、忘记密码与首次修改密码 8~64 位、账号名校验；
2. model：`t_user` 新增 `phone`/`must_change` 列（仅显式传入时追加 INSERT 列，保持原有 4 参数 SQL 兼容）、按手机号查询、`t_sms_code` 参数化 CRUD（发送频控计数、最新验证码查询、一次性 used=0 原子更新）；
3. service：模拟验证码生成 6 位数字与 dev_code 回显、同号码频控（9203）、一次性消耗与复用拦截（9204）、场景隔离、过期（9205）；手机号验证码登录（未绑定 9206、禁用 2002、成功返回 must_change）、忘记密码重置、手机号绑定唯一校验（9202）；企业负责人首次登录强制修改（账号名唯一 2004、清除 must_change、重签 token；非 must_change 账号调用 9208）；check_permission 对 must_change=1 用户锁定业务接口（9207）、allow_must_change 放行；个人中心企业展示与企业名查询 fail-safe、无企业老账号区分、手机号绑定；
4. route：公开接口（发送验证码/验证码登录/忘记密码）匿名可访问并按统一映射返回错误码，强制修改与绑定手机号接口匿名 401/1002。

新增 `t_sms_code` 表（schema.sql 共 21 张表），`t_user` 追加唯一 `phone` 与 `must_change`；错误码 9201～9208；页面 P23～P24。全程 monkeypatch 数据访问与日志，不连数据库；原有 886 条 pytest 基线全部通过（合计 931 条）。

## 9. 需求覆盖矩阵

**表 13 需求到用例覆盖矩阵**

| 需求编号 | 对应用例 |
| --- | --- |
| FR-01 登录与身份校验 | TC-I01～I04、TC-F01、TC-P01、TC-P10、TC-U21、TC-U23 |
| FR-02 账号管理 | TC-I05～I10、TC-F02、TC-P02 |
| FR-03 全局操作日志 | TC-I11～I12、TC-F03、TC-P07、TC-P09 |
| FR-04 基础档案管理 | TC-I13～I21、TC-F04、TC-B11～B12、TC-P08 |
| FR-05 批次生命周期 | TC-I22～I30、TC-I54～I59（看板只读增强）、TC-F05、TC-F11、TC-C01、TC-C07、TC-P04、test_batch_board.py（16 例） |
| FR-06 温湿度监测 | TC-I31～I35、TC-F06、TC-C04～C05 |
| FR-07 滞环告警 | TC-U01～U11、TC-I36～I40、TC-F07、TC-B01～B10、TC-B13～B14、TC-J01～J06、TC-C02、TC-C06、TC-P03 |
| FR-08 质检管理 | TC-U12～U16、TC-I41～I44、TC-F08、TC-C03、TC-P05～P06 |
| FR-09 溯源查询 | TC-I45～I46、TC-F09、TC-C03 |
| FR-10 运输路线 | TC-I（路线相关）、TC-P09 |
| FR-11 报表导出 | TC-I（CSV 报表相关）、TC-I60～I63（PDF 导出）、TC-F12、test_report_pdf.py 与 test_report_dto.py/test_report_route.py 新增用例 |
| FR-12 站内通知 | TC-P10、TC-I（通知相关） |
| FR-13 品类阈值模板 | TC-I47～I53、TC-F10、test_threshold_service.py（15 例） |
| FR-14 冷链设备台账 | TC-I64～I71、TC-F13、test_equipment.py（14 例）、test_trace_service.py（equipment 字段） |
| FR-22 校准提醒与设备维保工单（维保申请 + 审核办结/驳回） | test_maintenance.py（34 例：申请与审核 DTO、落库固定待审核、非待审核 7004、办结联动设备 7005、驳回不联动、权限与错误码映射） |
| FR-23 企业注册/邀请码/多租户/个人中心 | test_tenant.py（52 例：DTO 校验、企业注册自动建管理员、邀请码生成/无效/过期/已使用/原子消耗、员工注册企业名称一致性校验 9111 与归属企业角色、跨企业成员 9109、昵称修改、头像白名单/大小/uuid 落盘、model 租户过滤与空上下文兼容、check_permission 租户上下文与企业管理员权限、路由鉴权与错误码映射） |
| FR-24 个人中心企业展示/手机号验证码登录/负责人首次登录强制修改 | test_sms_auth.py（45 例：手机号/验证码 DTO、t_sms_code 参数化 CRUD、模拟验证码频控/一次性/场景隔离/过期、验证码登录与忘记密码、手机号绑定唯一、首次登录强制修改与 9207 锁定、个人中心企业展示与老账号区分、路由鉴权与错误码映射） |
| BR-01 滞环判定 | TC-U01～U11、TC-B01～B10、TC-J01～J06 |
| BR-02 质检备注 | TC-U12～U16、TC-I41～I43、TC-F08 |
| BR-03 角色权限 | TC-U21～U23、TC-P01～P10 |
| BR-04 批次流转 | TC-U17～U20、TC-I24～I27、TC-C07 |
| BR-05 原始数据保护 | TC-F06、TC-C04～C05（接口无写入口） |
| NFR-06 可复现性 | 表 1 测试环境、TC-C04～C05 |
| NFR-08 可测试性 | 第 4～8 章全部用例 |
| NFR-10 一致性 | TC-S01～S06、TC-J01～J06 |

## 10. 缺陷记录模板

**表 14 缺陷记录表**

| 缺陷编号 | 发现用例 | 等级 | 缺陷描述 | 责任人 | 状态 | 复测用例 | 复测结果 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D-001 | 待填写 | 待填写 | 待填写 | 开发者 | 待修复 | 待填写 | 待复测 |

状态取值：待修复、已修复、已复测、已关闭。测试准出要求：阻断与严重缺陷全部关闭，一般缺陷有明确处理结论，轻微缺陷可留存说明。

## 11. 测试执行记录与结论

**表 15 执行记录表**

| 测试层次 | 用例总数 | 通过数 | 失败数 | 阻塞数 | 执行人 | 执行日期 |
| --- | --- | --- | --- | --- | --- | --- |
| 单元测试 | 23 | 待填 | 待填 | 待填 | 待填 | 待填 |
| 接口测试 | 46 | 待填 | 待填 | 待填 | 待填 | 待填 |
| 功能测试 | 9 | 待填 | 待填 | 待填 | 待填 | 待填 |
| 专项边界测试 | 37 | 待填 | 待填 | 待填 | 待填 | 待填 |
| 静态校验 | 6 | 待填 | 待填 | 待填 | 待填 | 待填 |
| 端到端测试（E2E） | 3 | 待填 | 待填 | 待填 | 待填 | 待填 |

**结论**：待测试执行完成后填写。达标口径为 9 项功能全部演示通过，BR-01～BR-05 规则行为可复现，四类边界场景无阻断或严重缺陷，静态校验无阻断性错误，端到端全链路闭环通过，缺陷记录状态闭环。当前自动化执行结果：pytest 785 项全通过（含统计报表中心 19 项、审计分析 22 项、通知增强 23 项、字典与配置 23 项、API 网关 23 项、属性测试 9 项、溯源报告 12 项、指标埋点 11 项、结构化日志 11 项、数据迁移 10 项、部署配置 10 项）、E2E 3 项全通过、六项静态门禁全绿。

## 12. 运行参数与初始化约定

以下参数已固化，作为测试执行与配置默认值；参数仍写入配置文件，不在代码中硬编码：

1. 温湿度仿真固定随机种子：`seed=20261201`，保证测试可复现。
2. 仿真采样间隔：`5s`。
3. 温湿度看板一次返回最近 `20` 条时序点，前端每 `3s` 自动刷新；TC-I35 的 `series` 字段按此约定校验。
4. `init_env` 初始化脚本内置预设账号、冷库、车辆、批次基础数据，密码哈希在部署时生成；测试用例按表 3 基础数据执行。
5. token 有效期为 2 小时，过期按 1002（401）处理；TC-P10 按此校验。
6. 日志分层：业务操作日志写入 MySQL `t_operation_log`，系统报错日志落本地 log 文件；测试时分别核查。
7. 并发测试按 2～10 个并发请求设计，具体并发度以测试环境为准。
8. 课程答辩若有额外格式要求，将同步至验收标准与本测试文档。

## 13. 批次流转流水线测试（新增 23 项，接口 94～97）

新增 `cold_chain/tests/test_dispatch.py`（23 项），全程 monkeypatch model / db 层，不连真实数据库；原有 931 条基线全部通过（合计 954 条）。分层覆盖：

| 层 | 覆盖点 |
| --- | --- |
| DTO | `DispatchDTO` 起点必填、车辆正整数校验（1001） |
| model | `assign_vehicle`/`release_vehicle` 原子状态条件 SQL、`dispatch_with_route` 含 `route_id` 参数化事务写入 |
| service 出库调度 | 成功链路（占位车辆+写路线+关联流转+日志）、批次不存在 3005、状态顺序 3006、无空闲车辆 3014、车辆非空闲/已绑在运批次 3015、原子占位冲突 3015、写库异常补偿释放车辆 |
| service 签收 | 成功释放车辆+完结路线、非转运中/无在运绑定/重复签收 3016 |
| trace_service | `pipeline()` 链路聚合、批次不存在 5004 |
| bp | 调度/签收白名单 `[operator, admin]`（质检员 403/1003）、空闲车辆与流水线三角色只读、错误码 3014/3016 统一映射 |

新增错误码 3014～3016 见 `docs/error_spec.md`；接口定义见 `docs/api.md` 第 5.25 节；DB 追加字段见 `docs/数据库设计文档.md`。三态枚举、滞环告警、质检备注强制规则与权限基线均未改动。

## 14. 企业成员邀请与角色权限体系测试（新增 80 项）

新增 `cold_chain/tests/test_enterprise_rbac.py`（80 项），全程 monkeypatch model / service 层，不连数据库；原有 954 条基线全部通过（合计 1034 条）。覆盖：

| 分类 | 覆盖点 |
| --- | --- |
| 角色权限 | 企业负责人本企业全权限与租户上下文、企业管理员继承管理员级权限但不越权操作员/质检员专属动作、操作员/质检员不可访问管理员白名单 |
| 邀请码 | DTO 允许企业管理员目标、拒绝企业负责人目标；企业负责人可生成企业管理员/操作员/质检员邀请码；企业管理员生成企业管理员邀请码被后端 403/1003 二次拦截；操作员/质检员无邀请权；未设置角色上下文按最小权限限制；员工注册自动绑定邀请目标角色；负责人邀请码记录不可注册 |
| 成员管理 | 负责人可启停企业管理员、可互转操作员/质检员；负责人不可改自身角色（2005）且不可被禁用/降级；企业管理员仅可管理操作员/质检员（启停、互转、重置密码），不可修改负责人或其他企业管理员，不可提权为管理员/负责人；成员状态/角色更新 DTO 白名单 |
| 账号管理越权防护 | 企业管理员/负责人不可通过账号管理创建平台管理员或降级企业负责人 |
| 流水线权限 | 企业管理员调用出库调度/签收/运输路线新增与状态更新被后端二次拦截 403/1003；操作员/系统管理员（兼容）/企业负责人可执行；企业负责人可访问企业邀请/成员管理路由（路由白名单保持 enterprise_admin 以兼容既有断言） |
| 车辆档案 | 车辆列表与空闲车辆下拉返回 status 字段（idle/transporting），权限边界沿用管理员/负责人维护、操作员仅选用、质检员仅查看；路由级验证负责人/企业管理员/兼容管理员可新增/编辑车辆，操作员与质检员 403/1003 |
| 告警与报表审计权限 | 告警确认允许负责人/企业管理员/操作员/兼容管理员并转发 remark（质检员 403/1003）；统计报表面向全部角色只读；审计分析仅负责人/企业管理员/兼容管理员（操作员/质检员 403/1003）；报表导出负责人/企业管理员/操作员可导出（质检员 403/1003）；成员列表仅负责人/企业管理员可查看（操作员/质检员 403/1003） |

## 15. 邀请注册自动账号编码规则测试（新增 13 项）

新增 `cold_chain/tests/test_account_code.py`（13 项），全程 monkeypatch model / service 层，不连数据库；原有 1034 条基线全部通过（合计 1061 条）。覆盖：

| 分类 | 覆盖点 |
| --- | --- |
| 账号格式 | `E<企业ID>_<角色标识>_<4位流水号>`：企业管理员 ADM、仓库操作员 OP、质检员 QC；忽略客户端传入 username；格式符合 `validate_username` |
| 流水号规则 | ADM / OP / QC 按角色独立从 0001 起算、互不占用；同角色连续注册流水号递增；与已有账号重名时消耗下一号重试且不回收；超过 4 位上限 9999 报 409/9112；企业不存在 9102；非法角色标识返回 None |
| 昵称 | DTO 昵称可选且仅校验长度（≤64）；未填默认同自动账号；允许不同成员使用相同昵称 |
| 负责人账号 | 企业注册负责人账号自定义且不调用成员流水号分配（不占号） |
| model 层取号 | `allocate_account_serial(enterprise_id, role_code)` 按角色列（adm_serial/op_serial/qc_serial）使用 `SELECT ... FOR UPDATE` 行锁 + 递增 UPDATE 并提交；企业不存在或角色标识非法返回 None |

新增错误码 9112 见 `docs/error_spec.md`；接口说明见 `docs/api.md` 第 5.23.2 节；DB 字段 `t_enterprise.adm_serial` / `op_serial` / `qc_serial` 见 `docs/数据库设计文档.md`。原有权限逻辑、三态枚举、滞环判定、质检备注强制规则均未改动。

## 16. 所有企业负责人/管理员新增车辆显式授权测试（新增 14 项）

新增 `cold_chain/tests/test_vehicle_archive_grant.py`（14 项），全程 monkeypatch model / service 层，不连数据库；原有 1047 条基线全部通过（合计 1061 条）。覆盖：

| 分类 | 覆盖点 |
| --- | --- |
| 显式白名单 | `archive_bp._ARCHIVE_MANAGER_ROLES` 显式包含 `enterprise_owner`/`enterprise_admin`/`admin`，不含 `operator`/`inspector` |
| 全企业授权 | 参数化企业 ID 1/7/42/10001 与负责人/企业管理员两类角色，均能新增车辆、租户上下文自动归属、白名单被真实透传 |
| 默认状态与租户 SQL | `insert_vehicle` 参数化 SQL 追加 `enterprise_id`、不显式写 `status`（DB 默认 idle） |
| 列表与空闲下拉 | 负责人/企业管理员车辆列表与 `/api/vehicles/available` 均返回 `status`（idle/transporting） |
| 越权边界 | 操作员/质检员新增车辆返回 403/1003 |

`route/archive_bp.py` 将档案维护白名单显式扩展至企业负责人/企业管理员/系统管理员，覆盖所有企业；操作员/质检员仍禁止维护，原有权限、账号编码与三态等基线不变。

## 17. 车牌号绑定与温湿度阈值筛选测试（新增 21 项）

新增 `cold_chain/tests/test_plate_dispatch.py`（21 项），全程 monkeypatch model / service 层，不连数据库；原有 1061 条基线全部通过（合计 1082 条）。覆盖：

| 分类 | 覆盖点 |
| --- | --- |
| DTO | `DispatchDTO` 支持 `plate_no`（车牌号优先）与 `vehicle_id`（兼容旧调用），二者缺失 1001、旧 `vehicle_id=0` 仍 1001；`VehicleFilterDTO` 筛选参数归一化 |
| 阈值筛选 | 无筛选返回全部空闲车辆；按批次生效阈值（车辆告警上限 ≤ 要求上限）筛选；手动阈值优先于批次阈值；仅温度维度筛选；批次三级阈值缺失 3003 降级不筛选；边界值判定 |
| 车牌号绑定 | 按车牌解析本企业空闲车辆主键并占位、写入流转记录；车牌非本企业/非空闲 3015 且不占位；旧 `vehicle_id` 参数兼容 |
| 接口与权限 | `GET /api/vehicles/available` 透传 `batch_id`/`temp_upper`/`humidity_upper`（三角色只读）；`POST /dispatch` 接受 `plate_no`；企业管理员 403/1003 |

接口定义见 `docs/api.md` 第 5.25.1 / 5.25.2 节；设计说明见 `docs/详细设计说明书.md`。三态枚举、滞环告警、质检备注强制规则、权限基线与旧 `/outbound` 契约均未改动。

## 18. 温湿度区间筛选口径修正与车辆温湿度调节申请测试（新增 23 项）

新增 `cold_chain/tests/test_vehicle_adjustment.py`（23 项），并修正 `test_plate_dispatch.py` 筛选口径为区间包含匹配；全程 monkeypatch model / service 层，不连数据库；原有 1082 条基线全部通过（合计 1105 条）。覆盖：

| 分类 | 覆盖点 |
| --- | --- |
| 区间包含匹配 | 车辆运行带 [hysteresis_lower, alarm_upper] × [humidity_lower, humidity_upper] ⊆ 货物要求区间才算适合（不过冷也不过热）；批次生效区间、手动区间优先、单侧边界、过冷/过热排除、边界相等、三级阈值缺失降级 |
| 调节申请 DTO | 目标温湿度区间四值必填、可选批次与备注 |
| 调节申请 service | 合法提交写入 adjusting 单、车辆不存在/非本企业 3007、重复调节中申请 3019、目标温度/湿度 L≥H 3003、完成调节事务更新车辆阈值并置 completed、申请单不存在/重复完成 3018 |
| 调节中车辆守卫 | 空闲车辆查询 SQL 带 NOT EXISTS 守卫排除调节中车辆（既有测试桩零改动） |
| 接口与权限 | 提交/完成白名单 operator/admin/owner（企业管理员与质检员 403/1003）、列表全员只读、错误码 3018/3019 |

新增表 `t_vehicle_adjustment`、接口 98～100、错误码 3018/3019 见 `docs/api.md` 第 5.26 节、`docs/数据库设计文档.md`、`docs/error_spec.md`。三态枚举、滞环告警、质检备注强制规则、车辆 idle/transporting 流转与既有 /outbound 契约均未改动。
