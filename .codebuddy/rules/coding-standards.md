---
name: coding-standards
description: 冷链两段溯源监测系统的编码规范与命名约定。在编写或修改 cold_chain/ 下 Python 代码、测试用例、SQL 与配置时适用，保证分层清晰、命名统一、注释完善、配置抽离，并可按 pyproject.toml 配置执行静态校验。
---

# 编码规范与命名约定

本文件是面向本项目的开发指引，定义编码与命名的统一约定。编写或修改代码时须遵循以下规则；术语、业务规则与技术栈逐字沿用《需求规格说明书》与 `AGENTS.md`。

## 1. 分层约定

系统按五层组织，上层依赖下层，不跨层调用、不反向调用：

```
表现层（页面 / 接口请求） → 应用层 route/ → 业务规则层 service/ → 数据访问层 model/ → 数据层 MySQL
```

| 层 | 目录 | 允许做的事 | 禁止做的事 |
| --- | --- | --- | --- |
| 应用层 | `route/` | 参数提取、调用 service、封装响应、声明准入角色 | 实现业务规则、直接编写 SQL |
| 业务规则层 | `service/` | 权限、滞环、备注、流转、阈值、日志、溯源聚合 | 直接操作数据库连接细节 |
| 数据访问层 | `model/` | SQL 封装、参数化查询、事务管理 | 实现业务规则 |
| 公共层 | `common/` | 响应封装、异常码、常量、JWT、工具 | 依赖 route / service / model |
| 配置层 | `config/` | 读取 ini 与环境变量，对外暴露 get_* 函数 | 硬编码本机路径、地址、密钥 |

独立仿真脚本 `simulator/` 只写 `t_env_data`，复用 `service.monitor_service` 的滞环判定，不调用业务接口、不对外提供 Web 服务。

## 2. 命名约定

| 对象 | 规范 | 示例 |
| --- | --- | --- |
| 变量、函数、方法 | `snake_case` | `evaluate_hysteresis`、`get_batch_by_no`、`batch_no` |
| 类名 | `PascalCase` | `BusinessError`、`QualityRemarkRequiredError` |
| 常量 | 大写 `SNAKE_CASE` | `EPSILON`、`STATE_ALARM`、`DECISION_TRIGGER`、`ROLE_ADMIN` |
| 模块 / 文件 | 全小写，含义与职责对应 | `auth_service.py`、`alert_model.py`、`schema.sql` |
| 蓝图 | 模块名加 `_bp` 后缀 | `auth_bp`、`archive_bp`、`monitor_bp` |
| 私有函数 | 单下划线前缀 | `_current_operator`、`_get`、`_verify_token` |
| 前端脚本 / 页面模板 | 同名对应 | `monitor.js` 对应 `monitor.html` |

术语统一：两段溯源、仓储段、转运段、生鲜批次、滞环告警、告警类型 `temp` / `humidity`、三角色（系统管理员 / 仓库操作员 / 质检员）逐字沿用需求规格表 1，不自行改写。

## 3. 注释与文档字符串

1. 模块首行写模块职责的中文文档字符串。
2. 关键函数写中文文档字符串，说明入参、返回与异常场景。
3. 业务规则分支添加中文注释，并标注对应需求编号（如 BR-01、BR-02）。
4. 注释与代码行为保持一致，不写与实现矛盾的说明。
5. 接口、字段或业务规则变更时，同步更新对应 Markdown 文档（见 `skills/SKILL.md`）。

## 4. 静态校验

`pyproject.toml` 已配置 ruff / black / isort，编码须满足：

- 行宽 88，与 black 保持一致；
- 目标版本 py38；
- ruff 规则集 E / F / W / I / N，其中 N 对应命名规范；
- 导入排序使用 isort 的 black profile，`known_first_party` 列本项目包。

提交前执行：

```bash
ruff check .
black --check .
isort --check-only .
```

## 5. 接口与响应

1. 统一响应结构 `{code, message, data}`，由 `common/resp.py` 的 `success` / `fail` / `page_result` 生成。
2. 错误码取自 `error_spec.md`，HTTP 状态码由 `common/exception.py` 的 `HTTP_STATUS_MAP` 按 code 统一映射，各模块不自行指定。
3. 路由显式声明准入角色，权限由 `auth_service.check_permission` 后端强制校验；管理员不自动放行。

## 6. 数据与配置

1. 所有 SQL 使用 `%s` 占位符与参数元组，禁止字符串拼接（避免 SQL 注入）。
2. 关键写入使用事务；`t_env_data` 的 `(batch_no, recorded_at)` 联合唯一索引兜底重复上报幂等。
3. 密码使用带盐哈希，禁止明文或简单 `hashlib`。
4. 数据库连接、密钥、阈值、仿真参数、看板参数全部从配置读取，不硬编码本机路径、地址与密钥。
5. 建表 SQL 支持重复执行，执行前确认目标库为演示库。

## 7. 测试

1. 测试用例放 `cold_chain/tests/`，使用 fixture 与 monkeypatch 隔离，不连接真实数据库。
2. 断言按错误码与枚举比对（如 `NONE / TRIGGER / RELEASE`），不使用布尔判断。
3. 用例编号与 `docs/test.md` 对齐（TC-U / TC-I / TC-F 等）。
4. 不篡改测试预期、不绕过校验。

## 8. 一致性

1. 同一业务逻辑仅保留一种实现写法，由业务规则层统一提供。
2. 变量名、函数名、类名、常量风格全项目统一。
3. 文档与代码的接口、字段、规则保持一致，不一致视为不达标。
