# gateway API 网关前置拦截模块（FR-19）

## 1. 模块职责

`gateway/` 是请求进入业务蓝图前的统一前置拦截层，对 `/api/*` 做请求追踪、IP 黑名单、全局限流、请求体大小、安全响应头与访问日志处理。**不改动任何现有业务接口与蓝图路由，fail-open 不阻断业务**（对应 `docs/需求规格说明书.md` FR-19、`docs/详细设计说明书.md` 5.10）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `constants.py` | 请求 ID 共享键（`G_REQUEST_ID`，与结构化日志共用）与网关常量 |
| `gateway_config.py` | 网关配置读取（总开关、IP 黑名单、限流、请求体上限、日志落点） |
| `gateway_core.py` | 前置/后置拦截核心逻辑（追踪、黑名单、限流、大小、安全头） |
| `middleware.py` | `init_gateway(app)` 注册 Flask `before_request`/`after_request` 钩子，fail-open |
| `gateway_bp.py` | 管理接口 67 `GET /api/gateway/status`、68 `GET /api/gateway/access-logs`（仅管理员只读） |
| `gateway_service.py` / `gateway_model.py` / `gateway_dto.py` | 网关状态/日志查询与入参校验 |

## 3. 对外暴露的能力

- 管理接口 67（当前配置与状态）、68（访问日志分页筛选，仅元数据：请求 ID/方法/路径/IP/状态码/耗时）。
- 错误码 9001（413 请求体过大）、9002（403 IP 黑名单）、复用 1006（429 全局限流）。
- 访问日志默认写本地日志；`access_log_target=database/both` 时写 `t_gateway_access_log`。

## 4. 关键约束与核心规则

- **fail-open**：配置缺失或网关内部异常时放行请求，绝不阻断业务；总开关关闭时完全透明。
- **不记敏感内容**：访问日志只记元数据，不记录请求体与 token（`security-review-checklist.md` S-08）。
- **非 /api 放行**：页面路由与静态资源不经过网关拦截逻辑。

## 5. 项目规约（工程规范）

**加载时机**：修改网关拦截规则、配置项、管理接口或访问日志时加载本节与 `review/code-review.md` 第 3 节。

- **不改业务接口**：网关只作为前置层，不得修改业务蓝图路由与既有 100 个接口；新增管理接口须同步 `docs/api.md` 与 `docs/概要设计说明书.md` 表 5。
- **参数化**：访问日志查询沿用 `model/` 参数化查询，筛选条件走 DTO 校验。
- **命名规范**：函数 `snake_case`、类 `PascalCase`、常量 `SNAKE_CASE`；配置项集中在 `gateway_config.py`，不在核心逻辑中硬编码。
- **评审与安全**：按需加载 `review/security-review-checklist.md` S-08；提交前 `python check_all.py` 6/6（基线 1119 项 pytest、22 张表）。