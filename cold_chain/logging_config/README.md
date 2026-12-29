# logging_config 结构化日志模块（路线 B-2）

## 1. 模块职责

`logging_config/` 以非侵入方式替换根 logger 的 handler，统一输出 JSON 结构化日志、绑定请求 ID、按级别分文件落盘；**fail-open，任何日志组件异常都不阻断业务**（对应 `docs/详细设计说明书.md` 5.13）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `json_formatter.py` | `JsonFormatter`：单行 JSON（time/level/logger/message/request_id，ERROR 含异常栈）与 `RequestIdFilter` |
| `structured_logging.py` | `init_structured_logging(app)`：挂载 5 级 RotatingFileHandler（debug/info/warning/error/critical）与幂等初始化 |

## 3. 对外暴露的能力

- `init_structured_logging(app)`：在 `app.py` 启动时容错调用；初始化失败仅降级标准输出。
- 请求 ID 从网关共享键 `gateway.constants.G_REQUEST_ID` 获取并注入日志字段。

## 4. 关键约束与核心规则

- **非侵入**：不改任何现有 `logging.*` 调用点，不修改业务代码与接口。
- **双链路隔离**：结构化日志落本地文件；业务操作日志写 MySQL `t_operation_log`，两条链路互不干扰。
- **fail-open**：Formatter/Filter 异常、落盘目录非法均降级处理，不向上抛错。

## 5. 项目规约（工程规范）

**加载时机**：调整日志格式、落盘级别、请求 ID 绑定或日志路径配置时加载本节。

- **路径相对化**：日志目录使用配置中的相对路径，不硬编码本机绝对路径（`docs/config.md` 第 9 章）。
- **不记敏感信息**：日志不得输出密码、token、密钥等敏感字段（`review/security-review-checklist.md` S-10）。
- **不新增接口/表**：本模块为纯工程化增强，不改动 100 个接口与 22 张表。
- **评审与基线**：按需加载 `review/code-review.md` L1；提交前 `python check_all.py` 6/6（基线 1119 项 pytest，`test_struct_logging.py` 11 项）。