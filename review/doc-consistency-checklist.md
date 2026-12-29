# 文档一致性评审清单（review/doc-consistency-checklist.md）

用于批量文档口径同步、版本验收与提交前一致性自查。操作步骤详见 `skills/SKILL.md`（冷链项目文档同步校验 9 步）；本清单给出当前统计口径基线与变更同步矩阵，按需加载。

## 1. 统计口径基线（唯一真源）

评审时以本表为基准，核对全部文档出现处逐字一致；任何一处不一致判 P1。

| 基线项 | 当前值 | 常见过时口径（须修正） |
| --- | --- | --- |
| 业务蓝图 | 23 个 | 6 个、18 个、19 个、21 个 |
| HTTP 接口 | 100 个（接口 1～100） | 25 个、50 个、72 个、77 个、93 个 |
| 数据表 | 22 张 | 9 张、13 张、16 张、17 张、18 张、21 张 |
| 页面 | 26 页面（Web 24 页 + UniApp 26 页） | 13 个、17 个、18 个 |
| 自动化 pytest | 1119 项 | 810 项、834 项、886 项、931 项 |
| 前端工具单测 | 67 例 | 57 例、66 例 |
| E2E 全链路 | 3 项 | — |
| 覆盖率 | 89.11% | — |
| 错误码 | 0～9002（含 7003～7005、5006～5008） | — |
| 核心规则 | BR-01～BR-05 | — |
| 需求编号 | FR-01～FR-24 | 仅 FR-01～FR-13 / FR-21 / FR-22 |

> 说明：部分文档中的「原 50 个接口」「原 13 张表」「接口 43 / 69」等表述为历史演进说明，属于正确的口径叙述，不判过时；过时指的是把**当前总数**写成旧值（如"本系统共 25 个接口"）。

## 2. 变更同步矩阵

| 变更类型 | 必须同步的位置 |
| --- | --- |
| 接口变更（路径/方法/参数/响应） | `docs/api.md`、`docs/概要设计说明书.md` 表 5、`docs/详细设计说明书.md`、`docs/需求规格说明书.md`、`cold_chain/route/` 声明、`review/README.md` 第 4 节、`README.md`、`AGENTS.md` |
| 字段变更（表/字段/类型/索引） | `cold_chain/db/schema.sql`、`docs/数据库设计文档.md`、`docs/需求规格说明书.md`、`docs/概要设计说明书.md`、`cold_chain/model/` SQL、`README.md`、`AGENTS.md` |
| 业务规则变更 | `docs/需求规格说明书.md`、`docs/概要设计说明书.md` 8.x、`docs/详细设计说明书.md`、`docs/error_spec.md`、`cold_chain/service/`、`docs/test.md`、`review/code-review.md` 第 4 节 |
| 运行参数变更 | `cold_chain/config/config.ini.example`、`docs/config.md`、`docs/详细设计说明书.md` 第 10 章、`cold_chain/simulator/simulate_env.py` |
| 页面变更 | `docs/页面规划说明书.md`、`cold_chain/route/page_bp.py`、`cold_chain/templates/layout.html`、`README.md`、`AGENTS.md` |
| 新增错误码 | `cold_chain/common/exception.py` 的 `HTTP_STATUS_MAP`、`docs/error_spec.md`、`docs/api.md` 表 1 |
| 统计口径变更 | 全仓库检索旧数字并逐处替换：`docs/`、`README.md`、`AGENTS.md`、`skills/SKILL.md`、`cold_chain/*/README.md`、`review/` |

## 3. 有意重复的一致性锚点（不得按 DRY 合并）

`docs/research.md`、`docs/proposal.md`、`docs/plan.md`、`docs/需求规格说明书.md`、`docs/数据库设计文档.md` 之间重复的核心定义、数据表清单、术语口径是有意保留的一致性锚点，各文档独立评审、自洽，不得改为"详见某文档表 N"的引用式写法。变更时须同步更新所有出现处。

## 4. 执行清单

- [ ] 全仓库检索过时数字（`6 蓝图`、`25 接口`、`72 个`、`9 张表`、`17 张`、`810` 等），确认当前总数口径已统一为本表基线。
- [ ] `skills/SKILL.md` 与 `cold_chain/*/README.md` 的接口数、蓝图数、表数、页面数已同步。
- [ ] `docs/api.md` 接口清单编号连续到 93，`docs/概要设计说明书.md` 表 5 到 93，`docs/页面规划说明书.md` 到 P24。
- [ ] `docs/error_spec.md` 表 1 与 `common/exception.py` 的 `HTTP_STATUS_MAP` 完全一致。
- [ ] 术语逐字一致：两段溯源、仓储段、转运段、生鲜批次、滞环告警、三角色、批次三态、FR/BR/NFR 编号。
- [ ] `AGENTS.md` 第 9 章文档同步清单所含文档全部核对到位。
- [ ] 静态校验与 1119 项 pytest 全通过（`python check_all.py` 6/6）。

## 5. 校验输出模板

```
# 文档一致性评审报告
评审范围：<本次变更 / 全量口径同步>
评审日期：YYYY-MM-DD
结论：一致 / 发现 N 处不一致

| 序号 | 校验项 | 结果 | 位置 | 说明与建议 |
| --- | --- | --- | --- | --- |
| 1 | 统计口径基线 | 一致/不一致 | ... | ... |
| 2 | 接口清单编号 | 一致/不一致 | ... | ... |
| 3 | 错误码映射 | 一致/不一致 | ... | ... |
| 4 | 术语与编号追溯 | 一致/不一致 | ... | ... |
| 5 | 有意重复锚点 | 一致/不一致 | ... | ... |
```
