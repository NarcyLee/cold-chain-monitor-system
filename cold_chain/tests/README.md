# tests 自动化测试模块

## 1. 模块职责

`tests/` 存放后端自动化测试（pytest），覆盖单元、接口集成、业务规则、并发幂等、属性测试与工程化组件；**全程 monkeypatch 隔离数据库与外部依赖，不连真实数据库、不签发真实 JWT**（`docs/test.md`）。

## 2. 目录内文件清单及作用

| 文件 | 覆盖范围 |
| --- | --- |
| `conftest.py` | 测试路径与公共夹具 |
| `test_hysteresis.py` / `test_property_based.py` | 滞环五分支、epsilon 边界、属性不变量（9 项） |
| `test_permission.py` / `test_quality_remark.py` | 三角色权限拦截、质检备注强制（5001） |
| `test_api_integration.py` | 原有 50 接口集成测试 72 项 + 接口注册与鉴权元测试 |
| `test_equipment.py` / `test_maintenance.py` | 设备台账 14 项、维保工单（FR-22）24 项 |
| `test_statistics.py` / `test_audit.py` | 统计报表（FR-15）19 项、审计分析（FR-16）22 项 |
| `test_notification_enhanced.py` / `test_dictionary_config.py` / `test_gateway.py` | 通知增强 23 项、字典配置 23 项、网关 23 项 |
| `test_quality_photo.py` / `test_trace_report.py` / `test_report_*.py` | 质检照片 15 项、溯源报告 12 项、报表/PDF 相关 |
| `test_metrics.py` / `test_struct_logging.py` / `test_alembic.py` / `test_docker_deploy.py` | 指标 11 项、结构化日志 11 项、迁移 10 项、部署 10 项 |
| 其余 `test_*` | DTO、service、model、工具函数、配置校验等单元测试 |

## 3. 对外暴露的能力

- 运行方式：仓库根目录 `python -m pytest -q`（使用 `cold_chain/venv` 解释器）；一键汇总 `python check_all.py`。
- 当前基线：**1119 项 pytest 全部通过**，覆盖率 89.11%（`coverage_report.py`）。

## 4. 关键约束与核心规则

- **隔离数据库**：所有用例 monkeypatch model 层或使用假数据，不依赖本地 MySQL。
- **基线不可篡改**：不得为通过而修改既有断言或跳过用例；修复缺陷须改实现不改预期（`AGENTS.md` 禁止事项）。
- **覆盖核心规则**：滞环枚举、原子确认（4004）、备注强制（5001）、权限白名单、维保联动（7003～7005）必须有正反用例。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改业务代码或测试用例时加载本节。

- **分层对应**：新增模块须配套 DTO/service/route 分层测试；新增错误码须补异常映射与权限分支测试。
- **命名规范**：文件 `test_<主题>.py`、函数 `test_<行为>`；中文文档字符串说明覆盖点。
- **同步口径**：新增测试文件/用例数须同步 `README.md`、`AGENTS.md`、`docs/test.md` 与 `review/README.md` 基线锚点。
- **评审与基线**：按需加载 `review/code-review.md` L1/L3；提交前 `python check_all.py` 6/6（当前 1119 项 pytest、89.11% 覆盖率）。