# metrics Prometheus 指标埋点模块（路线 B-1）

## 1. 模块职责

`metrics/` 以非侵入钩子埋点请求量、耗时、进行中与业务错误四类指标，并暴露 `/metrics` 运维端点（非 `/api` 业务接口，不计入 100 个业务接口）；**fail-open，埋点异常不阻断业务**（对应 `docs/详细设计说明书.md` 5.12）。

## 2. 目录内文件清单及作用

| 文件 | 作用 |
| --- | --- |
| `metrics_registry.py` | 四类指标定义与文本导出：`coldchain_http_requests_total`、`coldchain_http_request_duration_seconds`、`coldchain_http_requests_in_flight`、`coldchain_business_errors_total` |
| `metrics_middleware.py` | `init_metrics(app)`：注入 before/after/teardown 钩子与 `/metrics` 端点，fail-open |

## 3. 对外暴露的能力

- `init_metrics(app)` 在 `app.py` 中注册（先于网关注册，确保请求起点被记录）。
- `/metrics` 返回 Prometheus 文本格式指标，供运维可观测使用。

## 4. 关键约束与核心规则

- **非侵入**：不改动 100 个业务接口、22 张表与业务规则，仅通过 Flask 钩子埋点。
- **依赖精确**：`prometheus_client==0.21.1` 写入 `cold_chain/requirements.txt`；缺失时降级为 no-op。
- **fail-open**：埋点函数异常被捕获，不向上抛错。

## 5. 项目规约（工程规范）

**加载时机**：调整指标名称/标签、新增埋点或排查 `/metrics` 端点时加载本节。

- **不改业务路由**：`/metrics` 为运维端点，不得放入 `/api` 前缀，不改变业务接口总数（93 个）。
- **命名规范**：指标名与标签沿用 `coldchain_*` 前缀；代码函数 `snake_case`、文件 `*_middleware.py`/`*_registry.py`。
- **评审与安全**：按需加载 `review/code-review.md` L1；不得在指标标签中暴露敏感信息；提交前 `python check_all.py` 6/6（基线 1119 项 pytest，`test_metrics.py` 11 项）。