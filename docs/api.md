# 面向中小生鲜企业的冷链两段溯源监测系统接口文档

## 1. 引言

### 1.1 编写目的

本文档定义系统后端 HTTP 接口的请求格式、响应结构、状态码、业务错误码与权限要求，作为前端页面、温湿度仿真数据接入与后端实现之间的对接标准。接口总数与路径沿用《方案设计》表 3 及《概要设计说明书》表 5：原 50 个（含品类阈值模板管理 5 个、批次看板 3 个只读、质检报告 PDF 接口 43 与设备台账 7 个接口）保持不变；人工授权新增统计报表中心 3 个只读接口（接口 51～53，FR-15）、操作日志审计分析 3 个管理员只读接口（接口 54～56，FR-16）与站内通知增强 3 个只读/标记接口（接口 57～59，FR-17）、数据字典与参数配置 7 个接口（接口 60～66，FR-18）与 API 网关管理 2 个只读接口（接口 67～68，FR-19）、全链路溯源报告 PDF 1 个接口（接口 69，路线 C）、扫码批次查询 1 个接口（接口 70，路线 A-1）、质检照片上传 2 个接口（接口 71 上传仅质检员、接口 72 查询质检员与管理员，路线 A-3）、设备维保工单 5 个接口（接口 73～77，FR-22）、企业多租户/邀请码/个人中心 11 个接口（接口 78～88，FR-23）、个人中心企业展示/手机号验证码登录/负责人首次登录强制修改 5 个接口（接口 89～93，FR-24）、批次流转流水线 4 个接口（接口 94～97，空闲车辆/出库调度/签收/溯源流水线）、车辆温湿度调节申请 3 个接口（接口 98～100，FR-25 授权新增），合计 100 个。权限口径沿用《需求规格说明书》表 8。文档中未明确的参数与取值以既有正式报告为准。

### 1.2 适用范围

本文档适用于 Web 管理端全部 100 个接口（原 50 个 + 统计报表中心 3 个 + 审计分析 3 个 + 通知增强 3 个 + 字典与配置 7 个 + API 网关管理 2 个 + 全链路溯源报告 PDF 1 个 + 扫码批次查询 1 个 + 质检照片上传 2 个 + 设备维保工单 5 个 + 企业多租户/邀请码/个人中心 11 个 + 个人中心企业展示/手机号验证码登录/负责人首次登录强制修改 5 个 + 批次流转流水线 4 个 + 车辆温湿度调节申请 3 个），涵盖认证、账号、日志、档案、批次、温湿度、看板、告警、质检、溯源、品类阈值模板、统计报表中心、操作日志审计分析、站内通知增强、数据字典/参数配置、API 网关管理、全链路溯源报告导出、扫码批次查询、质检照片上传、设备维保工单、企业注册与多租户隔离、邀请码与员工注册、企业成员管理、个人中心（昵称、头像、企业展示与手机号绑定）、模拟验证码登录与忘记密码、负责人首次登录强制修改。温湿度仿真脚本不通过 HTTP 接口写入数据，以独立进程直接写库，不在本文档范围内；架构预留的真实传感器接入接口以 `t_env_data.source` 字段区分数据来源，当前演示阶段不启用。

### 1.3 接口基线

| 基线项 | 约定 |
| --- | --- |
| 风格 | RESTful，使用 HTTP 方法表达操作语义 |
| 路径前缀 | `/api` |
| 请求与响应格式 | JSON，字符编码 UTF-8 |
| 字段命名 | snake_case，与数据库字段名保持一致 |
| 认证方式 | Bearer Token，登录接口除外 |
| 权限校验 | 应用层前置拦截 + 业务规则层二次校验 |
| 时间格式 | `YYYY-MM-DDTHH:MM:SS`，如 `2026-12-01T10:30:00` |
| 数值类型 | 温度、湿度为数字类型，保留两位小数 |

## 2. 通用请求约定

### 2.1 请求头

| 请求头 | 是否必填 | 说明 |
| --- | --- | --- |
| `Content-Type` | 是（含请求体时） | 固定为 `application/json` |
| `Authorization` | 是（登录接口除外） | 格式为 `Bearer <token>`，token 由登录接口返回 |

### 2.2 参数位置

- **路径参数**：用于定位单个资源，如 `/api/batches/<id>` 中的 `id` 为批次主键；`/api/trace/<batch_no>` 中的 `batch_no` 为批次编号。
- **查询参数**：用于筛选、分页与时间范围，如 `status`、`batch_no`、`start_time`、`page`、`page_size`。
- **请求体**：用于创建或更新资源，以 JSON 对象提交。

### 2.3 分页约定

列表类接口统一支持 `page` 与 `page_size` 查询参数：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `page` | integer | 否 | 1 | 页码，从 1 开始 |
| `page_size` | integer | 否 | 20 | 每页条数，上限由配置决定 |

分页响应结构：

```json
{
  "list": [],
  "total": 0,
  "page": 1,
  "page_size": 20
}
```

### 2.4 枚举取值

| 字段 | 取值 | 含义 |
| --- | --- | --- |
| `role` | `admin` / `operator` / `inspector` | 系统管理员 / 仓库操作员 / 质检员 |
| `status`（账号） | `1` / `0` | 启用 / 禁用 |
| `status`（批次） | `new` / `in_storage` / `in_transit` | 新建 / 在库 / 转运中 |
| `operation_type` | `inbound` / `outbound` | 入库 / 出库 |
| `source` | `simulate` / `sensor` | 仿真生成 / 传感器采集（预留） |
| `alarm_type` | `temp` / `humidity` | 温度告警 / 湿度告警 |
| `status`（告警） | `pending` / `confirmed` | 未处理 / 已确认 |
| `status`（运输路线） | `planned` / `in_progress` / `completed` | 计划 / 运输中 / 已完成 |
| `result` | `pass` / `fail` | 合格 / 不合格 |
| `threshold_source` | `batch_override` / `template` / `archive` | 批次生效阈值三级来源：批次覆盖（override_*）/ 品类阈值模板 / 档案兜底 |
| `device_type` | `sensor` / `gateway` / `recorder` | 采集设备类型：传感器 / 网关 / 记录仪 |
| `status`（设备） | `active` / `offline` / `fault` / `calibrating` | 设备状态：在用 / 离线 / 故障 / 校准中 |

前端下拉选项、状态文案与颜色映射均以本表为准，不在页面中另设口径。

## 3. 统一响应结构与错误码

### 3.1 响应结构

所有接口使用统一响应结构：

```json
{
  "code": 0,
  "message": "success",
  "data": {}
}
```

- `code`：业务错误码，`0` 表示成功，非 `0` 表示失败。
- `message`：结果说明，失败时为可读原因。
- `data`：成功时为业务数据，失败时为 `null` 或含补充信息。

### 3.2 HTTP 状态码约定

| 状态码 | 含义 | 典型场景 |
| --- | --- | --- |
| 200 OK | 查询、更新或操作成功 | 列表查询、详情查询、确认告警、重置密码 |
| 201 Created | 创建资源成功 | 新增账号、档案、批次、质检单 |
| 400 Bad Request | 请求参数校验失败 | 必填缺失、格式错误、取值非法 |
| 401 Unauthorized | 未登录或凭证无效 | 未携带 token、token 过期、账号密码错误 |
| 403 Forbidden | 权限不足 | 越权访问非授权功能 |
| 404 Not Found | 资源不存在 | 账号、批次、告警、溯源编号不存在 |
| 409 Conflict | 资源冲突 | 账号名、冷库编号、车牌、批次编号重复 |
| 422 Unprocessable Entity | 业务规则校验失败 | 质检备注必填、阈值大小关系、流转状态顺序、重复确认 |
| 500 Internal Server Error | 服务端内部错误 | 未捕获异常，写入日志 |

### 3.3 业务错误码表

**表 1 业务错误码表**

| 错误码 | 含义 | HTTP 状态码 |
| --- | --- | --- |
| 0 | 成功 | 200 / 201 |
| 1001 | 请求参数校验失败（必填缺失、格式或类型错误） | 400 |
| 1002 | 未登录或凭证无效、已过期 | 401 |
| 1003 | 权限不足（越权访问） | 403 |
| 1004 | 请求路径或方法不存在 | 404 |
| 1005 | 服务端内部错误 | 500 |
| 2001 | 账号或密码错误 | 401 |
| 2002 | 账号已禁用 | 401 |
| 2003 | 账号不存在 | 404 |
| 2004 | 账号已存在（用户名冲突） | 409 |
| 2005 | 禁止修改自身角色 | 422 |
| 2006 | 角色取值非法 | 400 |
| 3001 | 冷库编号重复 | 409 |
| 3002 | 车牌号重复 | 409 |
| 3003 | 阈值大小关系不满足（L ≥ H） | 422 |
| 3004 | 批次编号重复 | 409 |
| 3005 | 批次不存在 | 404 |
| 3006 | 批次流转状态顺序不符 | 422 |
| 3007 | 绑定车辆档案不存在或出库未绑定车辆 | 404 / 422 |
| 3008 | 质检员无权修改批次流转数据 | 403 |
| 3009 | 运输路线不存在 | 404 |
| 3010 | 运输路线状态非法 | 400 |
| 3011 | 报表导出范围过大（未收窄条件、跨度超限或批次过多） | 400 |
| 3012 | 品类阈值模板不存在 | 404 |
| 3013 | 该品类阈值模板已存在 | 409 |
| 3014 | 本企业暂无空闲车辆，禁止强行分配出库 | 409 |
| 3015 | 所选车辆非空闲或已绑定在运批次 | 409 |
| 3016 | 当前批次不满足签收条件（非转运中或无在运绑定） | 422 |
| 6001 | 通知不存在或不属于当前用户 | 404 |
| 4002 | 时间段参数不合法（格式错误或起始晚于结束） | 400 |
| 4003 | 告警记录不存在 | 404 |
| 4004 | 告警已确认，不可重复确认 | 422 |
| 4005 | 告警类型取值非法 | 400 |
| 5001 | 存在未处理告警且判合格时备注必填 | 422 |
| 5002 | 质检结论取值非法 | 400 |
| 5003 | 质检单不存在 | 404 |
| 5004 | 溯源批次编号不存在 | 404 |
| 5005 | 当前角色不允许提交质检 | 403 |
| 5006 | 质检照片文件类型不支持（仅 jpg/jpeg/png/gif/webp） | 400 |
| 5007 | 质检照片文件超过大小上限 | 413 |
| 5008 | 质检照片不存在 | 404 |
| 7001 | 设备不存在 | 404 |
| 7002 | 设备编号重复 | 409 |
| 7003 | 维保工单不存在 | 404 |
| 7004 | 维保工单状态非法 | 400 |
| 7005 | 下次校准时间必须晚于维保时间 | 422 |
| 8001 | 字典条目/系统参数键重复 | 409 |
| 8002 | 字典条目/系统参数不存在 | 404 |
| 9001 | 请求体超过网关上限 | 413 |
| 9002 | 请求来源 IP 命中网关黑名单 | 403 |
| 1006 | 请求过于频繁（全局限流，复用） | 429 |

说明：错误码按号段划分，1xxx 为通用与认证，2xxx 为账号，3xxx 为档案与批次，4xxx 为温湿度与告警，5xxx 为质检与溯源，6xxx 为通知，7xxx 为设备与维保工单，8xxx 为字典与参数配置，9xxx 为网关拦截。号段内未列出的错误码为预留，不得在代码中自行使用；新增错误码须在本文档同步登记。

### 3.4 错误响应示例

```json
{
  "code": 5001,
  "message": "该批次存在未处理告警，判定合格时必须填写备注",
  "data": null
}
```

前端统一按 `code` 分支处理：`1002` 跳转登录页；`1003`、`3008`、`5005` 提示权限不足；其余错误码展示 `message`。

## 4. 认证与权限

### 4.1 认证方式

1. 调用 `POST /api/auth/login` 成功后，从响应 `data.token` 取得 token。
2. 后续请求在 `Authorization` 请求头中携带 `Bearer <token>`。
3. token 有效期为 2 小时（取自配置项 `token_expire_hours`，见《配置说明 config.md》）；无效、过期或缺失时返回 `401` 与错误码 `1002`。
4. 登录失败提示不区分"账号不存在"与"密码错误"，统一返回 `2001`，避免账号枚举。
5. 所有登录尝试均写入操作日志，含操作人、时间、类型、内容、IP。

### 4.2 权限对照

**表 2 接口权限对照表**

| 接口编号 | 路径 | 系统管理员 | 仓库操作员 | 质检员 |
| --- | --- | --- | --- | --- |
| 1 | POST /api/auth/login | 公开 | 公开 | 公开 |
| 2 | POST /api/auth/logout | 可 | 可 | 可 |
| 3～7 | 账号与日志 | 可 | 不可 | 不可 |
| 8～13 | 档案管理 | 可 | 不可 | 不可 |
| 14～16 | 批次新建 / 入库 / 出库 | 只读 | 可 | 只读 |
| 17～18 | 批次查询 | 只读 | 只读 | 只读 |
| 19～20 | 温湿度查询与看板 | 只读 | 只读 | 只读 |
| 21 | 告警查询 | 可 | 可 | 可 |
| 22 | 告警确认 | 可 | 可 | 不可 |
| 23 | 质检提交 | 不可 | 不可 | 可 |
| 24 | 质检查询 | 只读 | 不可 | 只读 |
| 25 | 溯源查询 | 只读 | 只读 | 只读 |
| 26～29 | 运输路线 | 可 | 可 | 只读 |
| 30 | 报表导出 | 可 | 可 | 不可 |
| 31～34 | 站内通知 | 可（仅本人） | 可（仅本人） | 可（仅本人） |
| 35 | 品类阈值模板列表 | 可 | 不可 | 不可 |
| 36 | 品类阈值模板新增 | 可 | 不可 | 不可 |
| 37 | 品类阈值模板详情 | 可 | 不可 | 不可 |
| 38 | 品类阈值模板修改 | 可 | 不可 | 不可 |
| 39 | 批次生效阈值查询 | 只读 | 只读 | 只读 |
| 40 | 批次状态分布统计 | 只读 | 只读 | 只读 |
| 41 | 看板批次筛选分页 | 只读 | 只读 | 只读 |
| 42 | 批次状态时间线 | 只读 | 只读 | 只读 |
| 43 | 质检报告 PDF 导出 | 可 | 可 | 不可 |
| 44 | 设备台账分页列表 | 只读 | 只读 | 只读 |
| 45 | 新增设备 | 可 | 不可 | 不可 |
| 46 | 修改设备 | 可 | 不可 | 不可 |
| 47 | 设备详情 | 只读 | 只读 | 只读 |
| 48 | 校准到期提醒 | 只读 | 只读 | 只读 |
| 49 | 采集质量统计 | 只读 | 只读 | 只读 |
| 50 | 按批次反查设备（溯源联动） | 只读 | 只读 | 只读 |

> 说明：接口 40～42 为批次生命周期看板的只读可视化接口，属 FR-05 的展示增强，不改变批次三态枚举、不新增状态流转业务；全部角色只读。接口 43 为质检报告 PDF 导出，仅管理员与仓库操作员可导出，质检员被拦截并返回 1003。接口 44～50 为冷链设备台账：查询类（44、47～50）全部角色只读，维护类（45、46）仅管理员，越权返回 1003 并留日志。

越权访问由后端拦截并返回 `403`（错误码 `1003` 或对应模块错误码），同时写入越权日志；前端隐藏入口仅作辅助，不作为权限控制依据。

## 5. 接口明细

### 5.1 认证模块

#### 5.1.1 POST /api/auth/login

**说明**：账号密码登录。请求体字段 `username`、`password`。**允许角色**：公开。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `username` | string | 是 | 账号 |
| `password` | string | 是 | 密码明文（传输层使用 HTTPS 或本地环境） |

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "token": "<token>",
    "user": { "id": 1, "username": "admin", "role": "admin", "status": 1 }
  }
}
```

**错误响应**

| HTTP 状态码 | 错误码 | 场景 |
| --- | --- | --- |
| 400 | 1001 | 账号或密码为空 |
| 401 | 2001 | 账号或密码错误 |
| 401 | 2002 | 账号已禁用 |

#### 5.1.2 POST /api/auth/logout

**说明**：退出登录，使当前 token 失效。**允许角色**：已登录用户。无请求体。

**成功响应** 200

```json
{ "code": 0, "message": "success", "data": null }
```

**错误响应**：401 / 1002（未登录或 token 无效）。

### 5.2 账号管理模块

#### 5.2.1 GET /api/accounts

**说明**：分页查询账号列表。**允许角色**：系统管理员。

**查询参数**：`page`、`page_size`、`username`（可选，模糊匹配）、`role`（可选）、`status`（可选）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      { "id": 1, "username": "admin", "role": "admin", "status": 1, "created_at": "2026-12-01T09:00:00" }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

说明：响应中不得返回 `password_hash`。

**错误响应**：401 / 1002；403 / 1003。

#### 5.2.2 POST /api/accounts

**说明**：新增账号并分配角色。**允许角色**：系统管理员。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `username` | string | 是 | 账号，全局唯一 |
| `password` | string | 是 | 初始密码，后端加密存储 |
| `role` | string | 是 | `admin` / `operator` / `inspector` |

**成功响应** 201

```json
{
  "code": 0,
  "message": "success",
  "data": { "id": 2, "username": "operator01", "role": "operator", "status": 1, "created_at": "2026-12-01T09:10:00" }
}
```

**错误响应**：400 / 1001；400 / 2006；409 / 2004；403 / 1003。

#### 5.2.3 PUT /api/accounts/<id>

**说明**：修改账号状态或角色。**允许角色**：系统管理员。

**路径参数**：`id`（账号主键）。

**请求体**（至少提供一项）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | integer | 否 | `1` 启用，`0` 禁用 |
| `role` | string | 否 | `admin` / `operator` / `inspector` |

**业务规则**：当 `id` 对应当前登录账号且请求体含 `role` 时，拒绝修改。

**成功响应** 200：返回更新后的账号对象，字段同 5.2.2。

**错误响应**：400 / 1001；400 / 2006；404 / 2003；422 / 2005；403 / 1003。

#### 5.2.4 POST /api/accounts/<id>/reset-password

**说明**：重置指定账号密码。**允许角色**：系统管理员。

**路径参数**：`id`（账号主键）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `new_password` | string | 是 | 新密码，后端加密存储 |

**成功响应** 200

```json
{ "code": 0, "message": "success", "data": { "id": 2, "username": "operator01" } }
```

**错误响应**：400 / 1001；404 / 2003；403 / 1003。

### 5.3 操作日志模块

#### 5.3.1 GET /api/logs

**说明**：分页检索全局操作日志，只读不可删除。**允许角色**：系统管理员。

**查询参数**：`operator`（可选）、`operation_type`（可选）、`keyword`（内容关键字，可选）、`start_time`、`end_time`（可选）、`page`、`page_size`。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1,
        "operator": "admin",
        "operation_type": "login",
        "content": "账号登录",
        "ip": "127.0.0.1",
        "created_at": "2026-12-01T09:00:00"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

**错误响应**：400 / 1001（时间格式不合法）；401 / 1002；403 / 1003。

### 5.4 档案管理模块

#### 5.4.1 GET /api/cold-storages

**说明**：分页查询冷库档案。**允许角色**：系统管理员。

**查询参数**：`page`、`page_size`、`code`（可选）。

**成功响应** 200：返回冷库档案列表，字段见 5.4.2。

**错误响应**：401 / 1002；403 / 1003。

#### 5.4.2 POST /api/cold-storages

**说明**：新增冷库档案，配置温度、湿度两套阈值。**允许角色**：系统管理员。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `code` | string | 是 | 冷库编号，唯一 |
| `name` | string | 是 | 冷库名称 |
| `category` | string | 否 | 存储品类 |
| `alarm_upper` | number | 是 | 温度告警上限 H_t（℃） |
| `hysteresis_lower` | number | 是 | 温度滞环解除阈值 L_t（℃），须小于 H_t |
| `humidity_upper` | number | 是 | 湿度告警上限 H_h（%） |
| `humidity_lower` | number | 是 | 湿度滞环解除阈值 L_h（%），须小于 H_h |
| `remark` | string | 否 | 备注 |

**成功响应** 201

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "code": "CS001",
    "name": "一号冷库",
    "category": "果蔬",
    "alarm_upper": 8.00,
    "hysteresis_lower": 6.00,
    "humidity_upper": 85.00,
    "humidity_lower": 80.00,
    "remark": null
  }
}
```

**错误响应**：400 / 1001；409 / 3001；422 / 3003；403 / 1003。

#### 5.4.3 PUT /api/cold-storages/<id>

**说明**：修改冷库档案。**允许角色**：系统管理员。**路径参数**：`id`（档案主键）。

**请求体**：同 5.4.2，可仅提交需修改的字段，但提交阈值时仍须满足大小关系。

**成功响应** 200：返回更新后的档案对象。

**错误响应**：400 / 1001；404（档案不存在）；409 / 3001；422 / 3003；403 / 1003。

#### 5.4.4 GET /api/vehicles

**说明**：分页查询冷链车辆档案（含 `status` 车辆状态 `idle`/`transporting`）。**允许角色**：企业负责人、企业管理员、系统管理员（维护，白名单显式列出 `enterprise_owner`/`enterprise_admin`/`admin`，适用所有企业）、质检员（只读查看）；仓库操作员不可访问整页档案（兼容既有基线），出库时通过接口 94 查看并选用本企业空闲车辆。

**查询参数**：`page`、`page_size`、`plate_no`（可选）。

**成功响应** 200：返回车辆档案列表，字段见 5.4.5。

**错误响应**：401 / 1002；403 / 1003。

#### 5.4.5 POST /api/vehicles

**说明**：新增冷链车辆档案，配置温度、湿度两套阈值，默认 `status=idle`（空闲、启用），租户上下文自动归属当前企业。**允许角色**：企业负责人、企业管理员、系统管理员（白名单显式授权，适用所有企业；操作员/质检员 403/1003）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `plate_no` | string | 是 | 车牌号，唯一 |
| `carrier` | string | 否 | 承运商 |
| `vehicle_type` | string | 否 | 车型 |
| `alarm_upper` | number | 是 | 温度告警上限 H_t（℃） |
| `hysteresis_lower` | number | 是 | 温度滞环解除阈值 L_t（℃），须小于 H_t |
| `humidity_upper` | number | 是 | 湿度告警上限 H_h（%） |
| `humidity_lower` | number | 是 | 湿度滞环解除阈值 L_h（%），须小于 H_h |
| `remark` | string | 否 | 备注 |

**成功响应** 201：返回车辆档案对象，字段同上。

**错误响应**：400 / 1001；409 / 3002；422 / 3003；403 / 1003。

#### 5.4.6 PUT /api/vehicles/<id>

**说明**：修改冷链车辆档案。**允许角色**：企业负责人、企业管理员、系统管理员（白名单显式授权，适用所有企业；操作员/质检员 403/1003）。**路径参数**：`id`（档案主键）。

**请求体**：同 5.4.5，可仅提交需修改的字段。

**成功响应** 200：返回更新后的档案对象。

**错误响应**：400 / 1001；404（档案不存在）；409 / 3002；422 / 3003；403 / 1003。

### 5.5 批次生命周期模块

#### 5.5.1 POST /api/batches

**说明**：新建唯一编号生鲜批次，初始状态为 `new`。**允许角色**：仓库操作员。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `batch_no` | string | 是 | 批次编号，全局唯一 |
| `product_name` | string | 是 | 品名 |

**成功响应** 201

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "batch_no": "B20260001",
    "product_name": "苹果",
    "status": "new",
    "created_by": "operator01",
    "created_at": "2026-12-01T10:00:00"
  }
}
```

**错误响应**：400 / 1001；409 / 3004；403 / 1003；质检员调用返回 403 / 3008。

#### 5.5.2 POST /api/batches/<id>/inbound

**说明**：入库登记，状态由 `new` 推进至 `in_storage`，生成流转记录。**允许角色**：仓库操作员。

**路径参数**：`id`（批次主键）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `location` | string | 否 | 入库位置（冷库或地点） |

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch": { "id": 1, "batch_no": "B20260001", "status": "in_storage" },
    "transfer": {
      "id": 1,
      "batch_no": "B20260001",
      "operation_type": "inbound",
      "location": "一号冷库",
      "vehicle_id": null,
      "created_at": "2026-12-01T10:05:00"
    }
  }
}
```

**错误响应**：404 / 3005；422 / 3006（当前状态不是 `new`）；403 / 1003；质检员调用返回 403 / 3008。

#### 5.5.3 POST /api/batches/<id>/outbound

**说明**：出库转运登记并绑定车辆，状态由 `in_storage` 推进至 `in_transit`，生成流转记录。**允许角色**：仓库操作员。

**路径参数**：`id`（批次主键）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `vehicle_id` | integer | 是 | 绑定车辆档案主键 |
| `location` | string | 否 | 目的地 |

**成功响应** 200：结构同 5.5.2，`status` 为 `in_transit`，`operation_type` 为 `outbound`，`vehicle_id` 为绑定值。

**错误响应**：404 / 3005；422 / 3006（状态不是 `in_storage`）；404 / 3007（车辆档案不存在）；422 / 3007（未绑定车辆）；403 / 1003；质检员调用返回 403 / 3008。

#### 5.5.4 GET /api/batches

**说明**：分页查询批次列表。**允许角色**：全部角色（只读）。

**查询参数**：`page`、`page_size`、`status`（可选）、`product_name`（可选，模糊匹配）。

**成功响应** 200：返回批次列表，字段见 5.5.1。

**错误响应**：401 / 1002。

#### 5.5.5 GET /api/batches/<id>

**说明**：查看批次详情及其流转记录。**允许角色**：全部角色（只读）。

**路径参数**：`id`（批次主键）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "batch_no": "B20260001",
    "product_name": "苹果",
    "status": "in_transit",
    "created_by": "operator01",
    "created_at": "2026-12-01T10:00:00",
    "transfers": [
      {
        "id": 1,
        "operation_type": "inbound",
        "location": "一号冷库",
        "vehicle_id": null,
        "created_at": "2026-12-01T10:05:00"
      },
      {
        "id": 2,
        "operation_type": "outbound",
        "location": "城东配送中心",
        "vehicle_id": 3,
        "created_at": "2026-12-01T12:00:00"
      }
    ]
  }
}
```

**错误响应**：404 / 3005；401 / 1002。

#### 5.5.6 GET /api/batches/lookup/<batch_no>（接口 70，路线 A-1）

**说明**：扫码质检轻量查询，按批次编号精确匹配并返回扫码填充所需字段（不返回阈值覆盖等内部字段）。与列表接口 5.5.4 的模糊查询、详情接口 5.5.5 的主键查询区分。**允许角色**：全部角色（只读）。批次不存在抛 3005。

**路径参数**：`batch_no`（批次编号，必填，长度 1～64，可含需 URI 编码的字符）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_no": "B20260001",
    "product_name": "苹果",
    "category": "水果",
    "status": "in_storage",
    "created_at": "2026-12-01T10:00:00"
  }
}
```

**错误响应**：400 / 1001（编号缺失或超长）；404 / 3005（批次不存在）；401 / 1002。

### 5.6 温湿度监测模块

#### 5.6.1 GET /api/env-data

**说明**：按批次与时间段查询温湿度时序数据。**允许角色**：全部角色（只读）。

**查询参数**

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `batch_no` | string | 是 | 批次编号 |
| `start_time` | string | 否 | 起始时间，格式 `YYYY-MM-DDTHH:MM:SS` |
| `end_time` | string | 否 | 结束时间，格式同上 |
| `page` | integer | 否 | 页码 |
| `page_size` | integer | 否 | 每页条数 |

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1,
        "batch_no": "B20260001",
        "temperature": 7.50,
        "humidity": 82.00,
        "recorded_at": "2026-12-01T10:00:00",
        "source": "simulate"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

说明：批次存在但时间段无数据时返回空列表，不视为错误；批次编号不存在时返回 404 / 3005。

**错误响应**：400 / 1001（缺少 `batch_no`）；400 / 4002（时间段不合法）；404 / 3005；401 / 1002。

#### 5.6.2 GET /api/dashboard/realtime

**说明**：温湿度实时看板数据，供 ECharts 渲染。**允许角色**：全部角色（只读）。

**查询参数**：`batch_no`（可选，不传时返回全局最新数据）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_no": "B20260001",
    "latest": { "temperature": 7.50, "humidity": 82.00, "recorded_at": "2026-12-01T10:30:00" },
    "series": [
      { "time": "2026-12-01T10:20:00", "temperature": 7.20, "humidity": 81.50 },
      { "time": "2026-12-01T10:30:00", "temperature": 7.50, "humidity": 82.00 }
    ],
    "statistics": {
      "temperature_max": 9.20,
      "temperature_min": 5.10,
      "humidity_max": 86.00,
      "humidity_min": 78.00
    }
  }
}
```

说明：`series` 返回的最新记录条数取自配置项 `series_limit`（默认 20 条），前端刷新间隔取自配置项 `refresh_seconds`（默认 3s），均见《配置说明 config.md》表 2；不在接口或页面中硬编码。

**错误响应**：404 / 3005；401 / 1002。

### 5.7 滞环告警模块

#### 5.7.1 GET /api/alarms

**说明**：分页查询告警列表，支持按状态、批次、告警类型筛选。**允许角色**：全部角色可读。

**查询参数**：`status`（`pending` / `confirmed`）、`batch_no`、`alarm_type`（`temp` / `humidity`）、`page`、`page_size`。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1,
        "batch_no": "B20260001",
        "alarm_type": "temp",
        "trigger_value": 9.50,
        "threshold": 8.00,
        "status": "pending",
        "triggered_at": "2026-12-01T10:15:00",
        "confirmed_by": null,
        "confirmed_at": null
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

说明：`trigger_value` 与 `threshold` 为该条告警对应指标在触发瞬间的快照值；温度告警记录温度值与温度上限，湿度告警记录湿度值与湿度上限。

**错误响应**：400 / 4005（告警类型取值非法）；401 / 1002。

#### 5.7.2 POST /api/alarms/<id>/confirm

**说明**：确认告警，状态由 `pending` 变更至 `confirmed`，记录确认人与时间、备注（`remark`）并写日志。**允许角色**：仓库操作员、企业负责人、企业管理员（本企业范围）、系统管理员；质检员仅查看（403/1003）。

**路径参数**：`id`（告警主键）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `remark` | string | 否 | 告警处理说明，写入操作日志内容 |

**成功响应** 200：返回更新后的告警对象，字段同 5.7.1，`status` 为 `confirmed`，`confirmed_by` 为当前账号，`confirmed_at` 为当前时间。

**错误响应**：404 / 4003；422 / 4004（重复确认）；403 / 1003（质检员）。

### 5.8 质检管理模块

#### 5.8.1 POST /api/quality-checks

**说明**：提交质检结果，执行质检备注强制规则（BR-02）。**允许角色**：质检员。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `batch_no` | string | 是 | 批次编号 |
| `result` | string | 是 | `pass` 合格 / `fail` 不合格 |
| `remark` | string | 否 | 备注；存在未处理告警且判合格时必填 |

**业务规则**：存在未处理告警（不限温度或湿度类型）且 `result` 为 `pass` 且 `remark` 为空时，拒绝提交；其余情况允许提交。同一批次允许多次提交，均存档保留。

**成功响应** 201

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "batch_no": "B20260001",
    "result": "pass",
    "remark": "已复核告警并处理完毕",
    "inspector": "inspector01",
    "created_at": "2026-12-01T14:00:00"
  }
}
```

**错误响应**：400 / 1001；400 / 5002；404 / 3005；422 / 5001（备注必填）；403 / 5005（管理员或操作员提交）。

#### 5.8.2 GET /api/quality-checks

**说明**：分页查询质检单。**允许角色**：质检员、系统管理员（只读）。

**查询参数**：`batch_no`（可选）、`result`（可选）、`page`、`page_size`。

**成功响应** 200：返回质检单列表，字段见 5.8.1。

**错误响应**：401 / 1002；403 / 1003。

#### 5.8.3 POST /api/quality-photos（接口 71，路线 A-3）

**说明**：上传质检照片（multipart/form-data），仅质检员可上传。文件字段 `file`，表单字段 `batch_no`（必填）、`check_id`（可选，关联质检单主键）。服务端做类型白名单（jpg/jpeg/png/gif/webp）、大小上限（默认 1MB，须小于网关 2MB 上限）、安全文件名（uuid 重新生成，不使用客户端原始文件名防路径穿越）；批次不存在抛 3005。不改变质检结论、三态与现有质检接口。图片二进制落本地目录，静态访问路径见响应 `file_path`。

**请求**：`Content-Type: multipart/form-data`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| file | file | 是 | 图片文件，类型白名单内、不超过大小上限 |
| batch_no | string | 是 | 关联批次编号 |
| check_id | int | 否 | 关联质检单主键 |

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_no": "B20260001",
    "check_id": 5,
    "file_name": "3f2a...c1.jpg",
    "file_path": "uploads/quality/3f2a...c1.jpg",
    "mime_type": "image/jpeg",
    "size_bytes": 20480,
    "uploader": "inspector01"
  }
}
```

**错误响应**：400 / 1001（参数非法）、5006（类型不支持）；413 / 5007（文件过大）；404 / 3005（批次不存在）；401 / 1002；403 / 1003（越权）。

> 上传的二进制通过非业务接口 `GET /uploads/quality/<file_name>` 访问（静态资源，不计入 100 个业务接口，`send_from_directory` 防路径穿越）。

#### 5.8.4 GET /api/quality-photos（接口 72，路线 A-3）

**说明**：分页查询质检照片元数据，质检员与管理员只读（操作员越权 1003）。**允许角色**：质检员、系统管理员。

**查询参数**：`batch_no`（可选）、`check_id`（可选）、`page`、`page_size`。

**成功响应** 200：返回照片元数据列表，字段见 5.8.3 响应 `data`。

**错误响应**：400 / 1001（check_id 非正整数）；401 / 1002；403 / 1003。

### 5.9 溯源查询模块

#### 5.9.1 GET /api/trace/<batch_no>

**说明**：按批次编号串联展示全链路溯源视图，覆盖仓储段与转运段。**允许角色**：全部角色（只读）。

**路径参数**：`batch_no`（批次编号）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch": {
      "batch_no": "B20260001",
      "product_name": "苹果",
      "status": "in_transit",
      "created_by": "operator01",
      "created_at": "2026-12-01T10:00:00"
    },
    "transfers": [
      { "operation_type": "inbound", "location": "一号冷库", "vehicle_id": null, "created_at": "2026-12-01T10:05:00" },
      { "operation_type": "outbound", "location": "城东配送中心", "vehicle_id": 3, "created_at": "2026-12-01T12:00:00" }
    ],
    "env_data": [
      { "temperature": 7.50, "humidity": 82.00, "recorded_at": "2026-12-01T10:00:00", "source": "simulate" }
    ],
    "alarms": [
      { "alarm_type": "temp", "trigger_value": 9.50, "threshold": 8.00, "status": "confirmed", "triggered_at": "2026-12-01T10:15:00" }
    ],
    "quality_checks": [
      { "result": "pass", "remark": "已复核告警并处理完毕", "inspector": "inspector01", "created_at": "2026-12-01T14:00:00" }
    ]
  }
}
```

说明：某类数据缺失时对应字段返回空数组，不视为错误；质检记录按 `created_at` 倒序取最新一条为当前结论，历史记录不删除、可查询。

**错误响应**：404 / 5004（批次编号不存在）；401 / 1002。

### 5.10 运输路线模块

#### 5.10.1 GET /api/routes

**说明**：分页查询运输路线。**允许角色**：全部角色（只读）。

**查询参数**：`batch_no`（可选）、`status`（可选：`planned` / `in_progress` / `completed`）、`page`、`page_size`。

**成功响应** 200：返回 `{list, total, page, page_size}`，元素含 `id, batch_no, origin, destination, waypoints, planned_departure, planned_arrival, status, remark, created_by, created_at`。

**错误响应**：401 / 1002。

#### 5.10.2 POST /api/routes

**说明**：新增运输路线，绑定转运中的批次。**允许角色**：仓库操作员、企业负责人、系统管理员（企业管理员仅查看、质检员只读）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `batch_no` | string | 是 | 关联转运批次编号，须处于 `in_transit` |
| `origin` | string | 是 | 起点 |
| `destination` | string | 是 | 终点 |
| `waypoints` | string | 否 | 途经点（逗号分隔） |
| `planned_departure` | string | 否 | 计划发车时间 |
| `planned_arrival` | string | 否 | 计划到达时间，不得早于发车 |
| `remark` | string | 否 | 备注 |

**成功响应** 201：返回路线对象，`status` 初始为 `planned`。

**错误响应**：400 / 1001；404 / 3005（批次不存在）；422 / 3006（批次非转运中）；403 / 1003。

#### 5.10.3 GET /api/routes/<id>

**说明**：路线详情。**允许角色**：全部角色（只读）。

**错误响应**：404 / 3009（路线不存在）；401 / 1002。

#### 5.10.4 PUT /api/routes/<id>/status

**说明**：更新路线状态。**允许角色**：仓库操作员、企业负责人、系统管理员（企业管理员仅查看、质检员只读）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | string | 是 | `planned` / `in_progress` / `completed` |

**成功响应** 200：返回更新后的路线对象。

**错误响应**：400 / 3010（状态非法）；404 / 3009（路线不存在）；403 / 1003。

### 5.11 报表导出模块

#### 5.11.1 GET /api/reports/export

**说明**：导出汇总报表，CSV 流直接返回，不落地临时文件。**允许角色**：系统管理员、仓库操作员；质检员无权限。

**查询参数**

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `batch_no` | string | 否 | 批次编号，精确匹配；留空时按时间范围导出 |
| `start_time` | string | 否 | 起始时间，支持 `YYYY-MM-DD`、`YYYY-MM-DD HH:MM[:SS]` 与 `datetime-local` 格式 |
| `end_time` | string | 否 | 结束时间，格式同上 |

说明：未指定 `batch_no` 时必须提供时间范围；单次时间跨度不超过 90 天；未指定批次时匹配到的批次数不超过 100。

**成功响应** 200

- `Content-Type`：`text/csv; charset=utf-8`
- `Content-Disposition`：`attachment; filename="cold_chain_report_YYYYMMDD_HHMMSS.csv"`
- 响应体：以 UTF-8 BOM 开头的 CSV，便于 Excel 正确识别中文。

CSV 分段结构：

| 段落 | 字段 |
| --- | --- |
| 【批次基础信息】 | 批次编号、品名、状态、创建人、创建时间 |
| 【流转记录】 | 批次编号、操作类型、地点、车辆ID、操作人、记录时间 |
| 【温湿度统计】 | 批次编号、指标、样本数、最小值、最大值、平均值 |
| 【告警记录】 | 批次编号、指标、触发值、阈值、状态、触发时间、确认人、确认时间 |
| 【质检记录】 | 批次编号、结论、备注、质检员、提交时间 |

说明：明细段落无数据时写"（无记录）"占位；状态、操作类型、结论等编码在 CSV 中转为中文展示。导出行为写入操作日志，日志内容记录批次、时间范围与批次数量。

**错误响应**：400 / 4002（时间格式非法或起始晚于结束）；400 / 3011（未收窄条件、时间跨度超过 90 天或批次数超过 100）；404 / 3005（指定批次不存在）；403 / 1003（质检员）。

### 5.12 站内通知模块

说明：本模块所有接口均以请求头 token 中的用户主键限定数据范围，**不接受**请求参数指定接收人，因此三种角色都只能访问本人通知；跨用户访问按 6001 处理。

#### 5.12.1 GET /api/notifications/unread-count

**说明**：查询本人未读通知数量，供导航铃铛红点使用。**允许角色**：全部角色。

**成功响应** 200

```json
{"code": 0, "message": "success", "data": {"unread": 3}}
```

**错误响应**：401 / 1002。

#### 5.12.2 GET /api/notifications

**说明**：分页查询本人通知，未读优先、同状态按创建时间倒序。**允许角色**：全部角色。

**查询参数**：`is_read`（`0` 未读 / `1` 已读，缺省为全部）、`page`、`page_size`。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1,
        "user_id": 2,
        "username": "operator01",
        "alarm_id": 8,
        "batch_no": "B20260001",
        "title": "冷链告警：温度超限",
        "content": "批次 B20260001 的温度采集值 9.50℃ 超过上限 8.00℃，请及时处理。",
        "is_read": 0,
        "created_at": "2026-12-01 10:15:00"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

说明：`title`、`content` 为告警触发时生成的快照文案；`alarm_id` 关联 `t_alarm` 主键，`batch_no` 便于跳转批次与溯源页面。

**错误响应**：400 / 1001（已读状态取值非法）；401 / 1002。

#### 5.12.3 PUT /api/notifications/<id>/read

**说明**：单条标记已读。**允许角色**：全部角色（仅本人通知）。

**路径参数**：`id`（通知主键）。

**成功响应** 200：`{"code": 0, "message": "success", "data": {"id": 1, "is_read": 1}}`

**错误响应**：404 / 6001（通知不存在或不属于当前用户）；401 / 1002。

#### 5.12.4 PUT /api/notifications/read

**说明**：批量标记本人通知为已读，仅更新未读记录。**允许角色**：全部角色（仅本人通知）。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `ids` | array[int] | 是 | 通知主键列表，去重后 1～100 条 |

**成功响应** 200：`{"code": 0, "message": "success", "data": {"updated": 2}}`

**错误响应**：400 / 1001（列表为空、元素非正整数或超过 100 条）；401 / 1002。

#### 5.12.5 GET /api/notifications/v2（接口 57，FR-16 授权新增）

**说明**：增强通知列表，在原有分页结果基础上返回 `category`/`priority`/`read_at` 三个新增字段。**允许角色**：全部角色（仅本人通知）。本接口为新增，原有 `GET /api/notifications`（接口 32）行为不变。

**查询参数**：`is_read`（0 未读 / 1 已读，可选）、`category`（`alarm`/`quality`/`system`，可选）、`priority`（`low`/`normal`/`high`，可选）、`page`/`page_size` 分页。非法分类或优先级 → 400 / 1001。

**成功响应** 200：`{"code":0,"data":{"list":[{"id":1,"is_read":0,"category":"alarm","priority":"high","read_at":null,...}],"total":1,"page":1,"page_size":20}}`

**错误响应**：400 / 1001（维度非法）；401 / 1002。

#### 5.12.6 GET /api/notifications/stats（接口 58，FR-16 授权新增）

**说明**：本人通知统计。**允许角色**：全部角色（仅本人，忽略查询参数中的 user_id，只认 token）。

**成功响应** 200：`{"code":0,"data":{"unread":3,"by_category":[{"category":"alarm","count":2},{"category":"quality","count":0},{"category":"system","count":0}],"by_priority":[{"priority":"low","count":0},{"priority":"normal","count":1},{"priority":"high","count":2}]}}`。分类与优先级按全量枚举输出，缺失补 0。

**错误响应**：401 / 1002。

#### 5.12.7 PUT /api/notifications/read-all（接口 59，FR-16 授权新增）

**说明**：一键将本人全部未读通知标为已读，同时写入 `read_at=NOW()`，返回实际更新条数。**允许角色**：全部角色（仅本人）。通知不支持物理删除，仅支持标记已读。

**成功响应** 200：`{"code":0,"data":{"updated":4}}`

**错误响应**：401 / 1002。

> 告警推送时自动归类：`category="alarm"`、`priority="high"`（FR-16）；原有通知接口（31～34）与 t_notification 原 9 字段定义保持不变，新增三字段均带默认值、追加在表末尾。

### 5.13 品类阈值模板模块

#### 5.13.1 GET /api/threshold-templates

**说明**：分页查询品类阈值模板列表（接口 35）。**允许角色**：系统管理员。

**查询参数**：`page`、`page_size`。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1,
        "category": "叶菜类",
        "alarm_upper": 8.00,
        "hysteresis_lower": 6.00,
        "humidity_upper": 85.00,
        "humidity_lower": 80.00,
        "remark": null,
        "created_by": "admin",
        "created_at": "2026-12-01T09:00:00"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

**错误响应**：401 / 1002；403 / 1003。

#### 5.13.2 POST /api/threshold-templates

**说明**：新增品类阈值模板（接口 36），`category` 全局唯一。**允许角色**：系统管理员。

**请求体**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `category` | string | 是 | 适用品类，全局唯一 |
| `alarm_upper` | number | 是 | 温度告警上限 H_t（℃） |
| `hysteresis_lower` | number | 是 | 温度滞环解除阈值 L_t（℃），须小于 H_t |
| `humidity_upper` | number | 是 | 湿度告警上限 H_h（%） |
| `humidity_lower` | number | 是 | 湿度滞环解除阈值 L_h（%），须小于 H_h |
| `remark` | string | 否 | 备注 |

**成功响应** 201：返回新增模板对象，字段同 5.13.1 的 `list` 元素，`created_by` 为当前账号。

**错误响应**：400 / 1001（必填缺失、格式错误）；409 / 3013（该品类阈值模板已存在）；422 / 3003（阈值大小关系不满足）；403 / 1003。

#### 5.13.3 GET /api/threshold-templates/<id>

**说明**：查看品类阈值模板详情（接口 37）。**允许角色**：系统管理员。**路径参数**：`id`（模板主键）。

**成功响应** 200：返回模板对象，字段同 5.13.1 的 `list` 元素。

**错误响应**：404 / 3012（品类阈值模板不存在）；401 / 1002；403 / 1003。

#### 5.13.4 PUT /api/threshold-templates/<id>

**说明**：修改品类阈值模板（接口 38）。**允许角色**：系统管理员。**路径参数**：`id`（模板主键）。

**请求体**：`category`、`alarm_upper`、`hysteresis_lower`、`humidity_upper`、`humidity_lower`、`remark`，可仅提交需修改的字段；提交阈值时仍须满足大小关系，修改品类时仍须保证品类唯一。

**成功响应** 200：返回更新后的模板对象，字段同 5.13.1 的 `list` 元素。

**错误响应**：400 / 1001；404 / 3012（模板不存在）；409 / 3013（品类重复）；422 / 3003（阈值大小关系不满足）；403 / 1003。

#### 5.13.5 GET /api/batches/<batch_no>/thresholds

**说明**：查询批次当前生效阈值及各字段来源（接口 39），只读、不触发告警判定。**允许角色**：全部角色（只读）。**路径参数**：`batch_no`（批次编号）。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "temp_upper": 8.00,
    "temp_lower": 6.00,
    "humidity_upper": 85.00,
    "humidity_lower": 80.00,
    "threshold_source": {
      "temp_upper": "template",
      "temp_lower": "template",
      "humidity_upper": "archive",
      "humidity_lower": "archive"
    }
  }
}
```

说明：阈值按【批次覆盖 → 品类模板 → 档案兜底】三级优先级解析：批次覆盖字段(override_*)最优先；其次按 template_id/category 命中的品类阈值模板；最后按批次阶段从档案读取（仓储段取冷库、转运段取车辆）。配置默认值仅用于初始化，不在判定代码中写死数值。`threshold_source` 逐字段标注来源，取值见 2.4：`batch_override` 表示取自批次覆盖字段，`template` 表示取自品类阈值模板，`archive` 表示取自档案兜底。

**错误响应**：422 / 3003（三级来源均缺失或阈值关系非法）；401 / 1002。说明：批次不存在或三级来源均无该阈值时抛 3003；`template_id` 找不到模板时不报错，自动降级到 `category` 模板或档案兜底，故本接口不返回 3012/3005。

### 5.14 批次生命周期看板模块（FR-05 只读可视化增强）

> 本模块为批次生命周期管理的只读可视化增强，只做查询聚合、可视化展示与筛选分页，不改变批次三态枚举、不新增状态流转业务、不写入任何记录。全部角色只读；越权由公共权限层拦截并记录日志。

#### 5.14.1 GET /api/batches/board/summary（接口 40）

**说明**：批次状态分布统计，返回三态（new / in_storage / in_transit）各自数量与总数，缺失状态补零。**允许角色**：全部角色（只读）。**请求参数**：无。

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "total": 12,
    "items": [
      {"status": "new", "count": 2},
      {"status": "in_storage", "count": 7},
      {"status": "in_transit", "count": 3}
    ]
  }
}
```

说明：`status` 取值与批次三态枚举一致（见 2.4）；`items` 顺序固定为新建→在库→转运中，缺失状态以 `count=0` 补齐。

**错误响应**：401 / 1002；403 / 1003。

#### 5.14.2 GET /api/batches/board/list（接口 41）

**说明**：看板批次筛选分页，复用批次列表查询，不产生第二套查询实现。**允许角色**：全部角色（只读）。

**请求参数**（均为可选，Query String）

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| batch_no | string | 批次编号，模糊匹配 |
| product_name | string | 品名，模糊匹配 |
| status | string | 状态，须为 `new` / `in_storage` / `in_transit`，非法抛 1001 |
| start_time | string | 创建时间起始，格式同报表接口 |
| end_time | string | 创建时间截止，须不早于起始时间 |
| page | int | 页码，默认 1 |
| page_size | int | 每页条数，默认 20，上限由配置决定 |

**成功响应** 200：`data` 为 `{list, total, page, page_size}` 分页结构，`list` 元素字段同接口 17（批次列表）。

**错误响应**：400 / 1001（状态非法、时间格式或先后关系非法、分页参数非法）；401 / 1002；403 / 1003。

#### 5.14.3 GET /api/batches/board/timeline（接口 42）

**说明**：单批次状态时间线，把批次新建事件与各次流转事件按时间升序合并展示，不写入任何记录。**允许角色**：全部角色（只读）。

**请求参数**

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| batch_no | string | 必填，批次编号 |
| start_time | string | 可选，时间范围起始 |
| end_time | string | 可选，时间范围截止 |

**成功响应** 200

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_no": "B20260001",
    "events": [
      {"time": "2026-01-01 08:00:00", "type": "new", "status": "new", "location": null, "operator": "op", "vehicle_id": null},
      {"time": "2026-01-01 09:00:00", "type": "inbound", "status": "in_storage", "location": "冷库A", "operator": "op", "vehicle_id": null},
      {"time": "2026-01-01 10:00:00", "type": "outbound", "status": "in_transit", "location": "上海", "operator": "op", "vehicle_id": 9}
    ]
  }
}
```

说明：`type` 取值为 `new` / `inbound` / `outbound`；`status` 为该事件后批次所处状态，流转到目标状态的映射与批次流转校验一致；无事件的批次返回空 `events` 数组。批次不存在抛 3005。

**错误响应**：400 / 1001（缺批次编号、时间格式非法）；401 / 1002；403 / 1003；404 / 3005（批次不存在）。

### 5.15 质检报告 PDF 导出模块（接口 43）

> 本接口内存生成单批次质检报告 PDF，不落地临时文件；仅管理员与仓库操作员可用，质检员被拦截（1003）。沿用报表导出的数据访问层，不新增数据表。

#### 5.15.1 GET /api/reports/quality/pdf（接口 43）

**说明**：按批次编号导出质检报告 PDF，内容含批次基础信息、质检单明细（结论/备注/质检员/时间）与告警概况。**允许角色**：系统管理员、仓库操作员（质检员 403 / 1003）。

**请求参数**（Query String）

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| batch_no | string | 必填，批次编号 |
| start_time | string | 可选，质检单起始时间，格式同报表接口 |
| end_time | string | 可选，质检单截止时间，须不早于起始时间 |

**成功响应** 200

- `Content-Type`：`application/pdf`
- `Content-Disposition`：`attachment; filename="quality_report_<batch_no>_<时间戳>.pdf"`
- `Cache-Control`：`no-store`
- 响应体：PDF 字节流，以 `%PDF` 开头，内嵌中文 CID 字体 STSong-Light。

**说明**：批次不存在抛 3005；缺批次编号抛 1001；时间格式或先后关系非法抛 4002；中文由 reportlab 内置 CID 字体渲染，脱离本机字体亦可显示。导出行为写入操作日志。

**错误响应**：400 / 1001（缺批次编号）、400 / 4002（时间非法）；401 / 1002；403 / 1003（质检员越权）；404 / 3005（批次不存在）。

### 5.16 冷链设备台账模块（接口 44～50）

> 设备台账记录温湿度采集设备的档案、校准与维保，按绑定批次反查设备用于溯源展示。查询类全部角色只读，维护类仅管理员。不提供人工修改原始采集值入口，原始数据仍只由仿真脚本写入。

#### 5.16.1 GET /api/equipment（接口 44）

**说明**：设备分页列表，全部角色只读。可选 `code`/`name`（模糊）、`device_type`（sensor/gateway/recorder）、`status`（active/offline/fault/calibrating）筛选，分页参数同通用约定。返回 `{list, total, page, page_size}`。

#### 5.16.2 POST /api/equipment（接口 45）

**说明**：新增设备，仅管理员。**请求体**：`code`（必填≤64，唯一）、`name`（必填≤128）、`device_type`（必填枚举）、`calibrate_cycle_days`（正整数，默认 365）、`status`（枚举，默认 active），以及 `location`/`zone`/`supplier`/`last_calibrated_at`/`maintenance_record`/`current_batch_no`/`remark` 可选项。**成功** 200/0 返回档案。**错误**：400/1001（必填/枚举/周期非法）；409/7002（编号重复）；403/1003（非管理员）。

#### 5.16.3 PUT /api/equipment/<id>（接口 46）

**说明**：修改设备，仅管理员。请求体为待改字段（可选，口径同新增，编号不可改）。**错误**：404/7001（设备不存在）；400/1001（字段非法）；403/1003。

#### 5.16.4 GET /api/equipment/<id>（接口 47）

**说明**：设备详情，全部角色只读。**错误**：404/7001。

#### 5.16.5 GET /api/equipment/calibration-due（接口 48）

**说明**：校准到期提醒，全部角色只读。`days_ahead`（可选，1～365，默认 30）天内到期的在用设备。**成功响应** `{days_ahead, items:[{id, code, name, last_calibrated_at, calibrate_cycle_days, due_at, overdue}]}`，`overdue` 表示已逾期。

#### 5.16.6 GET /api/equipment/quality（接口 49）

**说明**：设备采集质量统计，全部角色只读。可选 `device_type` 筛选。按设备关联批次聚合 `t_env_data`，返回 `[{id, code, name, device_type, status, sample_count, first_recorded_at, last_recorded_at}]`，样本数为 0 表示未绑定批次或无采集数据。

#### 5.16.7 GET /api/equipment/by-batch/<batch_no>（接口 50）

**说明**：按批次反查关联设备（溯源联动），全部角色只读。返回 `{batch_no, items:[...]}`；溯源接口在五类核心数据外附 `equipment` 字段（展示增强，不改变五类数据）。

**通用错误响应**：401 / 1002；403 / 1003（越权）；404 / 7001（设备不存在）；409 / 7002（编号重复）；400 / 1001（参数非法）。

### 5.17 统计报表中心模块（接口 51～53，FR-15 授权增值模块）

跨批次聚合统计，全部角色只读，不改变任何业务状态；数据为脱敏聚合值，全部来自现有 22 张表的查询聚合，**不新建数据表**。与接口 39/43（单批次明细导出）定位不同：本模块面向经营看板，提供跨批次的概览、分组统计与趋势。

查询参数（三接口通用）：`start_time`、`end_time` 可选（格式复用报表口径，归一为 `YYYY-MM-DD HH:MM:SS`，起始不得晚于结束，否则 400/4002）；`dimension` 仅分组统计接口使用，白名单 `batch_status/category/cold_storage/alarm_type/quality_result/daily_trend`，非法取值 400/1001。

#### 5.17.1 GET /api/statistics/overview（接口 51）

**说明**：经营概览。返回 `{batch_total, alarm_total, alarm_pending, quality_total, quality_pass, quality_fail, pass_rate, avg_temperature, avg_humidity, max_temperature, min_temperature, env_samples}`。合格率 = pass/(pass+fail)×100，保留两位，无质检单为 0；温度湿度均值保留两位，无数据为 0.0。

#### 5.17.2 GET /api/statistics/group（接口 52）

**说明**：分组统计。按 `dimension` 分发：`batch_status` 返回 `{total, items:[{status,label,count}]}`（三态补零）；`category` 返回 `[{category,count}]`（品类为空归入"未分类"）；`cold_storage` 按最近一次入库 location 统计 `[{cold_storage,count}]`；`alarm_type` 返回 `[{alarm_type,label,count}]`（温度/湿度补零）；`quality_result` 返回 `[{result,label,count}]`（合格/不合格补零）；`daily_trend` 返回 `[{day,count}]`。缺省 `batch_status`。

#### 5.17.3 GET /api/statistics/trend（接口 53）

**说明**：批次新建日趋势。返回 `[{day,count}]`，按 `created_at` 日期聚合，用于趋势折线图。

**通用错误响应**：401 / 1002（未登录）；403 / 1003（越权）；400 / 1001（维度非法）；400 / 4002（时间格式或顺序非法）。

### 5.18 操作日志审计分析模块（接口 54～56，FR-16 授权增值模块）

基于 `t_operation_log` 的只读审计分析，**仅系统管理员可访问**（与原有日志检索接口 `GET /api/logs` 权限一致），不改动 `t_operation_log` 表结构与原有日志接口，不写入/删除任何日志。查询参数（三接口通用）：`start_time`、`end_time` 可选（格式复用报表口径，起始不得晚于结束，否则 400/4002）；`dimension` 仅分组统计接口使用，白名单 `operation_type/operator/hour/day`，非法取值 400/1001。

#### 5.18.1 GET /api/audit/overview（接口 54）

**说明**：审计概览。返回 `{total_logs, unique_operators, login_failed, forbidden_access, sensitive_ops, export_ops}`：日志总数、独立操作人数、登录失败次数、越权访问次数、敏感权限操作次数（`reset_password + create_account + update_account`）、导出次数（`export_report + export_quality_pdf`）。无数据时各字段为 0。

#### 5.18.2 GET /api/audit/group（接口 55）

**说明**：分组统计。按 `dimension` 分发：`operation_type`（缺省）返回 `[{operation_type,count}]`；`operator` 返回 `[{operator,count}]`；`hour` 返回 `[{hour,count}]`（0~23 共 24 项，缺失小时补 0）；`day` 返回 `[{day,count}]`。

#### 5.18.3 GET /api/audit/anomalies（接口 56）

**说明**：异常行为检测。返回 `{total, items:[{anomaly_type,label,level,operator,count,last_time,description}]}`，按等级 `high → medium → low`、次数降序排序。审计规则：`brute_force` 高频登录失败（同一操作人 `login_failed` ≥ 3 次，高危）；`forbidden_access` 越权访问尝试（中危）；`sensitive_ops` 敏感权限操作（中危）；`night_ops` 非工作时段操作（0:00–5:59，低危）。

**通用错误响应**：401 / 1002（未登录）；403 / 1003（越权，仅管理员可访问）；400 / 1001（维度非法）；400 / 4002（时间格式或顺序非法）。

### 5.19 数据字典与参数配置模块（接口 60～66，FR-18 授权增值模块）

新增两张表 `t_data_dict`（数据字典）与 `t_system_config`（系统参数）。**数据字典仅用于术语展示、参数配置仅展示与维护，二者都不接入现有业务判定逻辑**（阈值/滞环/质检规则仍按原实现），不改动任何业务规则、原数据表与既有业务接口。查询全员只读，维护仅系统管理员。

#### 5.19.1 GET /api/data-dicts（接口 60）

**说明**：分页查询数据字典。参数：`dict_type`/`code`/`enabled`/`keyword` 可选，`page`/`page_size` 分页。返回 `{list:[{id,dict_type,code,label,description,sort_order,enabled,remark,created_by,created_at}],total,page,page_size}`。全角色只读。

#### 5.19.2 POST /api/data-dicts（接口 61）

**说明**：新增字典条目，仅管理员。请求体：`dict_type`/`code`/`label` 必填（限长 64/64/128），`description`/`sort_order`/`enabled`/`remark` 可选。重复（同 dict_type+code）→ 409 / 8001。成功返回条目数据。

#### 5.19.3 PUT /api/data-dicts/<id>（接口 62）

**说明**：修改字典条目，仅管理员。白名单字段：`label`/`description`/`sort_order`/`enabled`/`remark`。不存在 → 404 / 8002。成功返回 `{id,updated}`。

#### 5.19.4 DELETE /api/data-dicts/<id>（接口 63）

**说明**：删除字典条目，仅管理员（字典允许删除，与通知只标记已读不同）。不存在 → 404 / 8002。成功返回 `{id,deleted}`。

#### 5.19.5 GET /api/system-configs（接口 64）

**说明**：分页查询系统参数。参数：`config_group`/`enabled`/`keyword` 可选，分页同接口 60。返回 `{list:[{id,config_key,config_value,config_group,description,value_type,enabled,remark,updated_by,created_at,updated_at}],total,page,page_size}`。全角色只读。

#### 5.19.6 POST /api/system-configs（接口 65）

**说明**：新增系统参数，仅管理员。请求体：`config_key`/`config_value`/`config_group` 必填，`value_type` 白名单 `string/int/float/bool`（默认 string），`description`/`enabled`/`remark` 可选。重复 config_key → 409 / 8001。

#### 5.19.7 PUT /api/system-configs/<id>（接口 66）

**说明**：修改系统参数，仅管理员。白名单字段：`config_value`/`description`/`value_type`/`enabled`/`remark`/`updated_by`。不存在 → 404 / 8002。成功返回 `{id,updated}`。

**通用错误响应**：401 / 1002（未登录）；403 / 1003（越权，维护仅管理员）；400 / 1001（参数非法）；404 / 8002（条目不存在）；409 / 8001（重复）。

### 5.20 API 网关管理模块（接口 67～68，FR-19 授权增值模块）

> API 网关是请求进入业务蓝图之前的**统一前置拦截层**，通过 Flask `before_request`/`after_request` 对 `/api/*` 生效，处理请求追踪、IP 黑名单、全局限流、请求体大小、安全响应头与访问日志。网关**不改动任何现有业务接口与蓝图路由**，且 fail-open：配置缺失或网关内部异常时使用内置默认值或直接放行，绝不阻断业务请求。管理接口仅管理员只读查询，配置通过 `config.ini` 的 `[gateway]` 段维护，不提供在线改配置入口。

#### 5.20.1 GET /api/gateway/status（接口 67）

**说明**：返回网关当前生效配置与拦截能力概览，仅管理员。`data` 字段：`enabled`、`request_id_header`、`rate_limit_enabled`、`rate_limit_max`、`rate_limit_window_seconds`、`max_content_length`（字节）、`security_headers_enabled`、`access_log_enabled`、`access_log_target`、`blacklist_size`。不含任何密钥等敏感值。

#### 5.20.2 GET /api/gateway/access-logs（接口 68）

**说明**：分页查询网关访问日志，仅管理员。参数：`ip`、`status_code`（100~599 整数）可选；分页同接口 60。返回 `{list:[{id,request_id,method,path,ip,status_code,cost_ms,created_at}],total,page,page_size}`。访问日志默认写本地日志，`access_log_target=database/both` 时写入 `t_gateway_access_log` 表；只记元数据，不记请求体与 token。

**通用错误响应**：401 / 1002（未登录）；403 / 1003（越权，仅管理员）；400 / 1001（分页或状态码非法）。

**网关前置拦截错误**：413 / 9001（请求体超过 `max_content_length`）；403 / 9002（来源 IP 命中黑名单）；429 / 1006（全局限流超限，复用既有码段）。这些错误由网关在业务接口之前返回，不经过业务蓝图。

### 5.21 全链路溯源报告 PDF（接口 69，路线 C）

> 本接口为独立新增的全链路溯源报告导出，与接口 43（单批次质检报告 PDF）定位不同：接口 69 聚合批次基础信息、流转记录、温湿度明细、告警记录、质检记录与关联设备，输出一份"批次追溯报告"。不改动接口 43 的任何行为，复用现有 22 张表，不建新表。

#### 5.21.1 GET /api/reports/trace/pdf（接口 69）

**说明**：导出全链路溯源报告 PDF，仅管理员与仓库操作员可导出（质检员 1003）。参数：`batch_no`（必填，批次编号）；`start_time` / `end_time` 可选（用于裁剪温湿度/告警明细，口径同接口 43）。返回 PDF 字节流，`Content-Type: application/pdf`，`Content-Disposition: attachment; filename="trace_report_<batch_no>_<时间戳>.pdf"`，`Cache-Control: no-store`。reportlab 内存渲染（BytesIO），不落地临时文件；中文用内置 STSong-Light CID 字体。

**错误响应**：401 / 1002（未登录）；403 / 1003（越权，质检员）；400 / 1001（批次编号缺失或时间格式非法）；404 / 5004（批次不存在）。

### 5.22 设备维保工单模块（接口 73～77，FR-22 授权增值模块）

> 本模块承接 FR-14 设备台账与 FR-17 站内通知能力：新增独立维保工单表 `t_maintenance_order` 并采用「维保申请 + 维保结果合一」，与 `t_equipment.maintenance_record`（设备档案维保记录摘要）明确区分、互不覆盖；保留接口 48 `calibration_due` 到期逻辑不改动。审核状态为 `pending`（待审核）→ `completed`（已办结）/ `rejected`（驳回）。权限：操作员可新建工单提交维保申请（仅填写设备与异常描述，不能填写维保结果、不能修改审核状态）；管理员（管理员系，企业负责人/企业管理员自动放行）可审核：办结时填写维保内容/结果/维保时间/维保人/下次校准时间并联动回写设备 `last_calibrated_at` 与 `calibrate_cycle_days`（清除逾期标记），或填写审核意见驳回；管理员可触发校准提醒推送；列表与详情管理员与操作员只读，质检员无访问入口（1003）。

#### 5.22.1 GET /api/maintenance/orders（接口 73）

**说明**：维保工单分页列表，管理员与操作员只读。参数：`equipment_id`（正整数）、`review_status`（pending/completed/rejected）、`result`（pass/fail）、`maintainer`（模糊）、`applicant`（申请人模糊）均可选；分页同接口 60。返回 `{list:[{id,equipment_id,issue,applicant,review_status,reviewer,review_comment,reviewed_at,maintenance_at,maintainer,content,result,next_calibration_at,created_at}],total,page,page_size}`。

#### 5.22.2 POST /api/maintenance/orders（接口 74）

**说明**：提交维保申请，操作员与管理员系均可调用。**请求体**：`equipment_id`（必填正整数）、`issue`（必填，异常描述 ≤512 字）。申请人生成规则为当前登录账号，审核状态固定 `pending`；不读取客户端传入的维保结果/内容/状态（操作员不能填写维保结果、不能修改完成状态）。成功返回工单数据（含 `applicant`、`review_status=pending`）。**错误**：400 / 1001（必填/类型/限长非法）、404 / 7001（关联设备不存在）、403 / 1003（越权角色）。

#### 5.22.3 PUT /api/maintenance/orders/<id>（接口 75）

**说明**：管理员审核维保工单，仅管理员系可调用（操作员 403/1003）。**请求体**：`review_status`（必填，仅 `completed` 办结或 `rejected` 驳回）、`review_comment`（审核意见 ≤512，驳回时必填）；当 `review_status=completed` 时还须提交 `maintenance_at`（维保时间）、`maintainer`（维保人 ≤64）、`content`（维保内容 ≤512）、`result`（pass/fail）、`next_calibration_at`（下次校准时间，须晚于维保时间）。仅待审核（`pending`）工单可审核；办结时联动回写设备校准信息并清除逾期标记，驳回不联动设备；记录审核人、审核意见与审核时间。**错误**：404 / 7003（工单不存在）、400 / 1001（必填/枚举/驳回缺意见/时间格式非法）、400 / 4002（时间格式非法）、422 / 7005（时间先后非法）、400 / 7004（非待审核状态）、404 / 7001（设备不存在）、403 / 1003（非管理员）。

#### 5.22.4 GET /api/maintenance/orders/<id>（接口 76）

**说明**：工单详情，管理员与操作员只读。**错误**：404 / 7003（工单不存在）；401 / 1002；403 / 1003（质检员）。

#### 5.22.5 POST /api/maintenance/calibration-notify（接口 77）

**说明**：扫描校准到期设备并向全部启用账号推送站内通知，仅管理员。参数 `days_ahead`（1～365，默认 30，可经 query 或 JSON body 传入，非法回退 30）。复用接口 48 的到期查询与 FR-17 站内通知能力，分类 `system`、优先级 `high`，按（接收人 + 标题 + 内容）去重，避免同一到期周期重复推送。返回 `{days_ahead,equipments,pushed}`。**错误**：401 / 1002；403 / 1003（非管理员）。

### 5.23 企业多租户、邀请码与个人中心（接口 78～88，FR-23）

> 角色规则：新租户体系不再设置跨企业平台全局超级管理员，由企业负责人（`enterprise_owner`，企业注册自动生成且全企业唯一，不可删除/降级）作为企业内最高权限，拥有本企业全部权限；企业管理员（`enterprise_admin`）由企业负责人通过邀请码创建，负责本企业档案、成员、报表、告警、审计等管理工作，但不执行新建批次、出库分配车辆、填写运输路线、批次签收等操作员业务动作。接口 80～85 由企业负责人与企业管理员访问：企业负责人可生成企业管理员/操作员/质检员邀请码，企业管理员仅可生成操作员/质检员邀请码（后端按当前登录角色强制拦截非负责人创建企业管理员/负责人邀请码，也不可生成负责人邀请码）；员工注册须提交企业名称 + 有效邀请码，企业名与邀请码所属企业一致才算注册成功（不一致 9111），注册成功自动归属邀请码所属企业与预设角色。邀请注册自动账号规则：企业负责人账号由企业注册时自定义（未填沿用 `ent<企业ID>admin` 兼容兜底，不占成员流水号）；企业管理员、仓库操作员、质检员由后端自动生成 `E<企业ID>_<角色标识>_<4位流水号>` 账号（角色标识：企业管理员 ADM、仓库操作员 OP、质检员 QC；ADM/OP/QC 流水号按角色独立存入 `t_enterprise.adm_serial`/`op_serial`/`qc_serial` 三列，各自从 0001 起算、由行锁事务原子递增、只增不减、永久不回收、互不占用，4 位上限 9999，超限 409/9112），昵称允许重复。平台预置系统管理员 `admin`（`enterprise_id` 为空）仅作为历史兼容账号保留，不再作为租户体系最高权限；操作员/质检员为企业内角色，不能管理成员与生成邀请码。
>
> 多租户隔离规则：登录用户 `enterprise_id` 非空时，所有业务查询/列表/详情/更新自动追加 `enterprise_id = 当前用户企业 ID` 过滤，企业 A 无法读取或修改企业 B 的批次、告警、质检、设备、工单、路线、通知等数据；`enterprise_id` 为空的历史老账号保持原有全量查询范围（兼容兜底）。新增错误码 9101～9112。

#### 5.23.1 POST /api/enterprise/register（接口 78）

**说明**：企业注册（公开，无需登录）。请求体：`enterprise_name`（必填 2~128）、`contact_person`（必填）、`contact_phone`（必填，电话格式）；可选 `admin_username`（负责人账号自定义，字母开头 3~32 位）/ `admin_password`（8~64 位）。企业名称唯一校验（重复 409/9101）；注册成功自动创建企业负责人账号（角色 `enterprise_owner`，全企业唯一且 must_change=1）并返回一次性初始凭据；未自定义账号时沿用兼容兜底 `ent<企业ID>admin`，负责人账号不占用成员账号流水号。返回 `{enterprise:{id,name,contact_person,contact_phone},admin:{username,password}}`。

#### 5.23.2 POST /api/enterprise/employee-register（接口 79）

**说明**：员工注册（公开，无需登录，必须携带企业名称与邀请码）。请求体：`enterprise_name`（必填 2~128，须与邀请码所属企业一致）、`password`（8~64）、`invite_code`、可选 `nickname`（1~64，允许重复，未填默认同自动账号）；旧字段 `username` 兼容接收但忽略。账号由后端自动生成：`E<企业ID>_<角色标识>_<4位流水号>`（角色标识：企业管理员 ADM、仓库操作员 OP、质检员 QC；ADM/OP/QC 流水号按角色独立从 0001 起算、互不占用，由数据库行锁事务按角色列原子递增，只增不减、永久不回收，与已有账号重名时继续取下一号重试）。成功后返回自动账号（`username`）、`role`、`nickname` 等，自动归属邀请码所属企业并分配目标角色（enterprise_admin / operator / inspector，取决于邀请码预设，禁止绑定 enterprise_owner），邀请码一次性原子消耗。错误：企业名称与邀请码所属企业不一致 400/9111、邀请码不存在/无效 400/9103、已过期 400/9104、已使用 409/9105、4 位流水号超过上限 409/9112、账号连续重名 409/2004。

#### 5.23.3 GET /api/enterprise/info（接口 80）

**说明**：查询当前企业所属企业信息，企业负责人/企业管理员可访问。未绑定企业返回 403/9108。

#### 5.23.4 GET /api/enterprise/invites（接口 81）

**说明**：查询本企业已生成邀请码列表（倒序），企业负责人/企业管理员可访问，返回 `[{id,enterprise_id,invite_code,target_role,expires_at,consumed,consumed_at,consumed_by,created_by,created_at}]`。

#### 5.23.5 POST /api/enterprise/invites（接口 82）

**说明**：生成一次性邀请码，企业负责人/企业管理员可访问；后端按当前登录角色强制校验目标角色范围：企业负责人可生成 `enterprise_admin` / `operator` / `inspector` 邀请码，企业管理员仅可生成 `operator` / `inspector` 邀请码（越权生成 enterprise_admin、或任何人生成 enterprise_owner 邀请码均被拦截，返回 403/1003 或 2006）。请求体：`target_role`（enterprise_admin/operator/inspector，非法 2006）、`expires_hours`（1~720，默认 24）。返回邀请码记录；邀请码默认未消耗。

#### 5.23.6 GET /api/enterprise/members（接口 83）

**说明**：分页查询本企业成员，企业负责人/企业管理员可访问；按租户上下文自动过滤，仅返回 `enterprise_id = 当前企业` 的账号；支持 `username`、`role`、`status` 筛选与 `page/page_size` 分页。

#### 5.23.7 PUT /api/enterprise/members/<id>（接口 84）

**说明**：修改本企业成员启停（`status` 0/1）或角色（operator/inspector），企业负责人/企业管理员可访问；企业管理员仅可管理操作员、质检员且仅支持操作员/质检员之间角色互转，不可修改企业负责人或其他企业管理员，也不能新增管理员/负责人；企业负责人可启停全部成员（负责人账号不可降级/禁用）但不能修改自身角色；目标不属于本企业返回 404/9109；禁止修改自身角色 422/2005。

#### 5.23.8 POST /api/enterprise/members/<id>/reset-password（接口 85）

**说明**：重置本企业成员密码，企业负责人/企业管理员可访问（企业管理员仅可重置操作员、质检员密码，不可重置负责人/管理员）。请求体 `new_password`（8~64）；目标不属于本企业返回 404/9109。

#### 5.23.9 GET /api/profile（接口 86）

**说明**：查询 token 对应本人资料（`id,username,role,enterprise_id,enterprise_name,has_enterprise,nickname,avatar,avatar_url,phone,must_change`），任意已登录角色；只能读取本人记录，未设置头像时 `avatar_url` 为空（前端显示默认头像）。FR-24 起补充所属企业名称与企业 ID，`has_enterprise` 为 `false` 表示无企业的历史存量老账号，`phone` 为绑定手机号（空=未绑定），`must_change` 为 1 表示企业负责人尚需完成首次登录强制修改。

#### 5.23.10 PUT /api/profile（接口 87）

**说明**：修改本人昵称。请求体 `nickname`（必填 1~64）；只修改 token 对应本人记录，不接受前端指定其他用户 ID。

#### 5.23.11 POST /api/profile/avatar（接口 88）

**说明**：上传本人头像（multipart 字段 `file`）。类型白名单 jpg/jpeg/png/gif/webp（非法 400/9106），大小上限 1MB（超限 413/9107），服务端以 uuid 重命名落盘至配置目录 `uploads/avatars/`，更新 `t_user.avatar`；静态访问 `GET /uploads/avatars/<filename>`（非业务接口，`send_from_directory` 防路径穿越）。

### 5.24 个人中心企业展示、模拟验证码登录与负责人首次登录强制修改（接口 89～93，FR-24）

> 新增能力叠加，不改动原账号密码登录接口（接口 1）与全部原有业务规则。手机号字段 `t_user.phone` 唯一（空值不冲突），仅 11 位中国大陆手机号可绑定；验证码为课设内部模拟服务（`t_sms_code` 表，6 位数字、5 分钟有效、一次性消耗、按「手机号 + 场景」隔离），发送接口在演示环境随响应返回 `dev_code` 供前端提示，不接入真实第三方短信。新增错误码 9201～9208。
>
> 权限边界：普通员工、质检员、企业管理员、系统管理员（历史兼容）、操作员登录流程不变；仅企业注册自动生成的 `enterprise_owner`（企业负责人）初始账号 `must_change=1`，首次登录须完成强制修改，完成前其 token 访问任何业务接口一律拦截为 403/9207，仅强制修改接口与退出登录放行。

#### 5.24.1 POST /api/auth/sms-code（接口 89）

**说明**：发送模拟验证码（公开，无需登录）。请求体：`phone`（11 位手机号，非法 400/9201）、`scene`（`login` / `reset_password` / `bind_phone`，非法 1001）。同手机号 60 秒内重复发送返回 429/9203。返回 `{phone,scene,expires_in,dev_code}`（课设演示验证码，5 分钟有效）。

#### 5.24.2 POST /api/auth/sms-login（接口 90）

**说明**：手机号 + 验证码登录（公开，叠加能力）。请求体：`phone`、`code`（6 位数字）。手机号未绑定返回 404/9206、账号禁用 401/2002、验证码错误/已使用 400/9204、过期 400/9205。成功返回 `{token,user}`，`user` 含 `must_change` 标记供前端决定是否跳转强制修改页。

#### 5.24.3 POST /api/auth/reset-password（接口 91）

**说明**：忘记密码（公开）。请求体：`phone`、`code`（`reset_password` 场景）、`new_password`（8~64）。手机号未绑定 404/9206，验证码校验通过后更新密码哈希，返回 `{id,username}`。

#### 5.24.4 POST /api/auth/force-change（接口 92）

**说明**：企业负责人首次登录强制修改账号名称与新密码（需登录，仅 `must_change=1` 账号可调用，否则 400/9208）。请求体：`username`（新账号名，3~32 且唯一，重名 409/2004）、`new_password`（8~64）、可选 `nickname`（1~64）。修改后清除 `must_change` 并重签 token，返回 `{token,user}`；完成前该账号访问其他业务接口均返回 403/9207。

#### 5.24.5 POST /api/profile/phone（接口 93）

**说明**：个人中心绑定本人手机号（任意已登录角色）。请求体：`phone`（11 位，格式非法 400/9201、已被他人绑定 409/9202）、`code`（`bind_phone` 场景验证码，错误/已使用 400/9204、过期 400/9205）。成功后更新 `t_user.phone` 并返回最新本人资料（含企业展示字段）。

### 5.25 批次流转流水线（接口 94～97，新增能力）

> 补齐「新建批次→入库→出库分配车辆并绑定运输路线→转运→签收→溯源查询」完整链路。全部采用新增接口，不改动既有批次/路线/溯源接口与三态枚举（new/in_storage/in_transit）；车辆状态 `t_vehicle.status`（idle/transporting）与签收共同保证同一车辆同一时间只能绑定一个在运批次。严格多租户隔离，仅操作/查看本企业数据。

#### 5.25.1 GET /api/vehicles/available（接口 94）

**说明**：查询本企业空闲车辆（`status=idle`），供出库调度下拉选择与温湿度区间筛选；全部已登录角色只读。响应 `data` 为数组，元素含 `id`、`plate_no`、`carrier`、`vehicle_type`、`status`、`alarm_upper`、`hysteresis_lower`、`humidity_upper`、`humidity_lower`。可选查询参数：`batch_id`（按批次生效温湿度区间【批次覆盖 → 品类模板 → 档案兜底】筛选适合车辆）、`temp_lower` / `temp_upper`、`humidity_lower` / `humidity_upper`（手动指定货物要求温湿度区间，优先于 `batch_id`，允许单侧边界）。筛选口径为「车辆运行温湿度带 ⊆ 货物要求区间」：车辆以档案阈值带 `[hysteresis_lower, alarm_upper]` × `[humidity_lower, humidity_upper]` 表示其运行带，须整体落在货物要求区间内（不过冷也不过热）；调节中（`t_vehicle_adjustment.status=adjusting`）的车辆不出现在列表中；不传筛选参数时返回全部本企业空闲车辆；批次三级阈值均缺失时降级为不筛选。

#### 5.25.2 POST /api/batches/<id>/dispatch（接口 95）

**说明**：出库调度，操作员、企业负责人、系统管理员可操作（企业管理员仅查看、质检员 403/1003）。请求体：`plate_no`（车牌号，推荐，按本企业空闲车辆档案解析绑定，与冷链车辆档案串接）或 `vehicle_id`（正整数，兼容旧调用），二者至少其一且车牌号优先；另含 `origin`（起点必填）、`destination`（终点必填）、`waypoints`（途经点可选）、`location`（可选，缺省取终点）。校验：批次须在库（否则 3006）、本企业无空闲车辆 409/3014、车牌或车辆非本企业空闲或已绑定在运批次 409/3015。成功后原子占位车辆为 `transporting`、创建 `in_progress` 运输路线、写入关联 `vehicle_id` 与 `route_id` 的出库流转记录并推进批次到 `in_transit`；后续写库异常补偿释放车辆。

#### 5.25.3 POST /api/batches/<id>/sign（接口 96）

**说明**：签收完成，操作员、企业负责人、系统管理员可操作（企业管理员仅查看、质检员 403/1003）。仅对转运中、且存在在运车辆与未完成路线的批次生效，否则 422/3016（重复签收同码）。成功后释放车辆为 `idle`、将运输路线置 `completed` 并写入 `signed_by`/`signed_at`，不改动批次三态。

#### 5.25.4 GET /api/trace/<batch_no>/pipeline（接口 97）

**说明**：全链路流转流水线聚合（全部角色只读），返回批次基础、`inbound` 入库冷库、`outbound` 出库记录、`vehicle` 分配车辆、`routes` 运输路线（含签收状态）；批次不存在 404/5004。独立于既有 `/api/trace/<batch_no>`（接口 21），不改变其五类核心返回结构。

### 5.26 车辆温湿度调节申请（接口 98～100，FR-25 授权新增）

> 提前申请把车辆调节到目标温湿度带，调节完成后车辆阈值更新并恢复可用；调节中的车辆暂不可出库绑定（由 `t_vehicle` 空闲查询 NOT EXISTS 守卫自动排除）。写操作白名单 `[operator, admin]`（企业负责人全权限放行、企业管理员仅查看、质检员只读），查询对所有已登录角色只读；严格多租户隔离。

#### 5.26.1 GET /api/vehicle-adjustments（接口 98）

**说明**：分页查询本企业车辆温湿度调节申请单（倒序），全部已登录角色只读。可选查询参数 `status`（adjusting/completed）。响应 `data` 含 `list`、`total`、`page`、`page_size`，单条含 `id`、`vehicle_id`、`batch_id`、`target_temp_lower`、`target_temp_upper`、`target_humidity_lower`、`target_humidity_upper`、`status`、`applicant`、`completed_by`、`remark`、`created_at`、`completed_at`。

#### 5.26.2 POST /api/vehicle-adjustments（接口 99）

**说明**：提交车辆温湿度调节申请，操作员、企业负责人、系统管理员可操作（企业管理员仅查看、质检员 403/1003）。请求体：`vehicle_id`（正整数必填）、`target_temp_lower` / `target_temp_upper` / `target_humidity_lower` / `target_humidity_upper`（目标温湿度区间四项必填数值，须满足 L < H 否则 3003）、`batch_id`（可选正整数，触发调节的批次）、`remark`（可选 ≤255）。车辆不存在或非本企业 404/3007；同一车辆已有调节中申请 409/3019。成功后写入 `adjusting` 申请单，车辆进入调节中暂不可出库绑定。

#### 5.26.3 POST /api/vehicle-adjustments/<id>/complete（接口 100）

**说明**：完成车辆温湿度调节，操作员、企业负责人、系统管理员可操作。事务更新车辆档案四个阈值字段为目标区间并将申请单置 `completed`，车辆恢复可用。申请单不存在/不属于本企业/非调节中 404/3018。

## 6. 前后端对接标准

### 6.1 请求封装约定

前端应建立统一请求层，集中处理以下事项，避免在页面中散落请求地址：

1. `baseURL` 取自配置文件，不在代码中硬编码主机地址。
2. 请求拦截器统一注入 `Authorization: Bearer <token>`。
3. 响应拦截器统一处理 `code`：`0` 放行；`1002` 清除 token 并跳转登录页；其余按 `message` 提示。
4. 列表页统一使用 `page`、`page_size` 与返回的 `total` 渲染分页控件。
5. 错误提示文案以接口返回的 `message` 为准，前端不另造口径。

### 6.2 对接流程

1. 后端按第 5 章实现接口，自测通过后通知前端。
2. 前端按接口清单逐条对接，先完成登录与权限拦截，再完成各业务页面。
3. 联调顺序：登录与权限 → 档案与批次 → 仿真数据写入 → 看板与曲线 → 滞环告警 → 质检 → 溯源。
4. 联调中发现接口变更，须先更新本文档，再同步修改前后端代码。

### 6.3 一致性约束

1. 字段名、枚举值、时间格式以本文档第 2 章为准，前后端不得各自定义。
2. 同一业务逻辑仅保留一种实现写法，前端不重复实现权限判定、滞环判定与质检备注校验。
3. 接口路径、请求字段、响应结构或错误码变更时，必须同步更新本文档及相关正式报告，否则视为不达标。
4. 新增错误码须在第 3.3 节登记；新增接口须补入第 5 章并同步《方案设计》表 3 与《概要设计说明书》表 5。

## 7. 运行与对接约定

以下参数已固化，写入配置文件，不在代码中硬编码：

1. token 有效期为 2 小时，过期返回 401 / 1002，前端跳转登录页。
2. 温湿度仿真固定随机种子 `seed=20261201`，采样间隔 `5s`，数据由独立脚本按需生成。
3. 温湿度看板一次返回最近 `20` 条时序点，前端每 `3s` 自动刷新；TC-I35 按此校验 `series` 字段。
4. 分页 `page_size` 默认值为 20，上限由后端配置项决定，前端分页控件据此限制。
5. 当前接口按无版本号设计；演示环境按本地或局域网 HTTP 部署，不对外提供 Web 服务。
