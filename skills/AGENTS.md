# skills/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充自编技能目录专属约束，根文件规则全部继承生效。

## 1. 目录用途
存放本项目自编的 AI 代理技能（skill）文件，提供可复用的开发辅助流程。当前为 `SKILL.md`（`cold-chain-doc-sync-check`：文档同步校验），用于接口、字段、业务规则或运行参数变更后，按 9 步核对全套文档与代码、SQL、配置模板的一致性，输出可定位的校验报告。另在 `.codebuddy/skills/cold-chain-module-loop/` 与 `.workbuddy/skills/cold-chain-module-loop/` 存放模块开发闭环技能，三处口径保持一致。

## 2. 包含文件
| 文件 | 说明 |
| --- | --- |
| `SKILL.md` | 文档同步校验技能：YAML frontmatter（name/description）+ 触发条件 + 9 步可执行操作 + 输出样例 + 禁忌事项 |
| `AGENTS.md` | 本文件：技能目录专属规约 |

技能 9 步：明确变更点 → 建立术语基线 → 核对需求编号可追溯性 → 核对业务规则口径一致 → 核对接口与错误码 → 核对数据字段 → 核对运行参数 → 确认有意重复锚点未被误合并 → 输出校验报告。

## 3. 执行方式
- 触发：接口/字段/业务规则/运行参数变更、模块结构调整或提交前例行自查时，按 `SKILL.md` 第 1 节触发条件加载并逐步执行。
- 操作：以根目录 `AGENTS.md` 与 `review/doc-consistency-checklist.md` 第 1 节统计口径基线为唯一真源，全仓库检索旧数字并逐处替换，套用 `SKILL.md` 第 3 节输出样例生成校验报告。
- 与评审配合：文档一致性专项加载 `review/doc-consistency-checklist.md`；评审总纲 `review/project-review-spec.md`；安全内容加载 `review/security-review-checklist.md`。

## 4. 边界约束
1. **必须自编且与项目相关**：技能内容须面向冷链两段溯源监测系统实际，禁止第三方 skill 直接拷贝或泛化模板；保留 YAML frontmatter（name、description）与清晰命名（`SKILL.md`）。
2. **可执行、结构化**：技能须含触发条件、分步可执行操作、输出样例与禁忌事项；不写空泛口号，不硬编码易过时的阶段主线或统计数字，基线一律引用 `AGENTS.md` 与 `review/doc-consistency-checklist.md`。
3. **口径一致**：技能中提及的接口数、蓝图数、表数、页面数、pytest/单测数须与权威基线一致，改动基线时同步三处技能副本（`skills/`、`.codebuddy/skills/`、`.workbuddy/skills/`）。
4. **有意重复锚点**：遵循 `review/doc-consistency-checklist.md` 第 3 节，不把 `research.md`/`proposal.md`/`plan.md`/`需求规格说明书.md`/`数据库设计文档.md` 之间的重复定义按 DRY 合并为引用式写法。
5. **不自行改业务**：技能只输出校验报告与整改建议，不自动修改需求与核心业务规则（BR-01～BR-05），冲突先人工确认。

## 5. 验收标准
- `SKILL.md` 含合法 frontmatter、触发条件、多步可执行流程、输出样例与禁忌事项，与项目实际强相关。
- 技能中统计口径与 `AGENTS.md:76`、`review/doc-consistency-checklist.md` 第 1 节完全一致，无过时阶段主线或旧数字。
- 三处自编技能（含 `.codebuddy/skills/`、`.workbuddy/skills/` 的模块闭环技能）口径一致。
- 文档同步校验后 `python check_all.py` 6/6 PASS。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
23 业务蓝图、100 接口、22 表、24 Web 页面（移动端 26 页面）、1119 项 pytest、67 项前端工具单测、3 项 E2E、覆盖率 89.11%；需求编号 FR-01～FR-24、规则 BR-01～BR-05、非功能 NFR-01～NFR-11。

## 按需加载
- 提交前文档同步：`skills/SKILL.md` + `review/doc-consistency-checklist.md`；新增模块闭环：`.codebuddy/skills/cold-chain-module-loop/SKILL.md`。
