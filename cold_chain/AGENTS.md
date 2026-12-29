# cold_chain/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充后端目录专属约束，根文件规则全部继承生效。

## 本目录特有约束
1. 本目录存放 Flask 后端源码：`common`、`config`、`dto`、`model`、`service`、`route`、`gateway`、`logging_config`、`metrics`、`migrations`、`scripts`、`simulator`、`templates`、`static`、`db`。
2. 禁止在此目录存放项目文档（除各模块 README/AGENTS）或 UniApp 前端代码；仿真脚本统一放在 `simulator/` 下，不散落到其他地方。
3. 新增模块遵循 `DB → model → service → dto → bp` 分层，禁止跨层调用；所有 SQL 必须参数化。
4. 虚拟环境使用 `cold_chain/venv`，执行脚本、pytest 均使用该环境 Python 解释器。
5. 错误码统一引用 `common/exception.py`，不在子模块硬编码 HTTP 状态码。
6. 不改动批次三态、滞环判定（返回 `NONE/TRIGGER/RELEASE` 枚举）、质检备注强制规则；不改权限边界与原始数据只读约束。

## 当前基线口径
- 23 个业务蓝图、100 个 HTTP 接口、22 张数据表、24 页面、1119 项 pytest、覆盖率 89.11%。
- 一键门禁：`python check_all.py`（6/6）；单测：`python -m pytest -q`。

## 按需加载索引
| 场景 | 加载 |
| --- | --- |
| 提交前快检 | `review/code-review.md` 第 1～2 节（L1） |
| 改接口/字段/页面 | `review/code-review.md` 第 3 节 + `review/doc-consistency-checklist.md`（L2） |
| 触碰 BR-01～BR-05 或 FR-22 联动 | `review/code-review.md` 第 4 节（L3） |
| 触碰鉴权/SQL/配置/密钥 | `review/security-review-checklist.md`（L4）+ `security-scan-report.md` |
| 各模块专属规约 | 对应子目录 `README.md` 的「项目规约（工程规范）」章节 |
