# common 公共工具模块

## 1. 模块职责

`common/` 是与具体业务无关的公共层，集中提供全系统复用的基础设施：统一响应结构、错误码与异常类、枚举常量、JWT token 工具。各层均可调用本模块，但本模块不依赖 route、service、model，避免循环依赖（对应《概要设计说明书》2.4 分层架构）。

模块与需求对应关系：FR-01（登录与身份校验）、BR-03（角色权限）、error_spec.md（异常规范）的基础支撑。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `resp.py` | 统一响应封装：`success` / `fail` / `page_result`，所有接口返回 `{code, message, data}` 结构 |
| `exception.py` | `BusinessError` 基类（携带 code / http_status / message）与各业务异常类；`HTTP_STATUS_MAP` 为全局唯一的错误码到 HTTP 状态码映射表 |
| `constants.py` | 枚举常量与浮点容差：告警类型、告警状态、批次状态、角色、状态机、滞环判定枚举、epsilon 等 |
| `jwt_util.py` | token 签发 / 校验 / 撤销 / 解析：有效期从配置读取，密钥不硬编码 |

## 3. 对外暴露的能力

- **统一响应**：`success(data)`、`fail(code, message)`、`page_result(items, total, page, page_size)`。
- **异常体系**：`BusinessError` 及 `ValidationError`(1001)、`UnauthorizedError`(1002)、`ForbiddenError`(1003)、`ThresholdConfigError`(3003)、`QualityRemarkRequiredError`(5001) 等；业务模块抛异常，应用层全局捕获后按映射表返回。
- **枚举常量**：`DECISION_NONE / TRIGGER / RELEASE`（滞环判定）、`STATE_NORMAL / STATE_ALARM`（状态机）、`EPSILON=1e-6`（浮点容差）、三角色与状态常量。
- **token 工具**：`generate_token(user)`、`verify_token(token)`、`revoke_token(token)`、`extract_token(header)`。

## 4. 关键约束与核心规则

- **错误码单一映射**：`http_status` 由 `HTTP_STATUS_MAP` 按 code 统一赋值，各模块不得自行指定 HTTP 状态码（对应 AGENTS.md 开发约束第 6 条）。
- **滞环判定枚举**：判定结果必须是 `NONE / TRIGGER / RELEASE` 枚举，不得返回布尔值；单元测试按枚举比对（对应《详细设计说明书》5.1、docs/test.md 表 4）。
- **浮点容差**：`EPSILON=1e-6` 用于阈值比较与相等边界判断，禁止直接用 `==`（对应 BR-01、AGENTS.md 开发约束第 3 条）。
- **token 安全**：有效期与签名密钥从配置读取，密钥不入库；token 有效期 2 小时，过期按 1002（401）处理；进程内维护撤销集合，退出登录即失效。
- **密码哈希**：`auth_service` 使用带盐哈希（`werkzeug`），禁止明文或简单 `hashlib`（对应 AGENTS.md 开发约束第 8 条）。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改异常类、错误码、响应封装、JWT 工具或公共常量时加载本节；日常业务改动无需加载。

- **单一实现**：异常基类与 `HTTP_STATUS_MAP` 只在本目录维护，业务模块只负责抛对应 `BusinessError` 子类，不自行指定 HTTP 状态码（AGENTS.md 约束 6）。
- **错误码登记**：新增错误码须同步 `docs/error_spec.md` 表 1 与 `docs/api.md` 表 1，不得使用号段内预留码（error_spec.md 2.2）。
- **命名规范**：模块/函数 `snake_case`、类 `PascalCase`、常量 `SNAKE_CASE`；公共常量集中在 `constants.py`，枚举在 `enums.py`（不重复书写字符串）。
- **禁止事项**：禁止在公共层引用 `route`/`service`/`model`（避免循环依赖）；禁止硬编码 token 密钥与有效期；禁止把敏感凭据写入日志或响应体。
- **评审与安全**：随代码改动按需加载 `review/code-review.md`（L1 规则）与 `review/security-review-checklist.md`（S-01～S-11）；提交前 `python check_all.py` 须 6/6 通过（当前基线 1119 项 pytest）。
