# web-tests/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充前端工具单测目录专属约束，根文件规则全部继承生效。

## 1. 目录用途
使用 Node 内置 `node:test`（无需额外依赖）对纯前端工具与移动端工具函数做单元测试，共 **67 例**，可用 `npm run test:web` 运行。测试目标是纯逻辑工具，不依赖浏览器/DOM/真实网络，不涉及后端权限与业务规则。

## 2. 包含文件
| 文件 | 覆盖对象与用例数 |
| --- | --- |
| `table-enhance.test.js` | `cold_chain/static/js/table-enhance.js`：CSV 转义、稳定排序、数值列、关键字过滤（10 例） |
| `scan-quality.test.js` | `uniapp/utils/scan.js`：扫码解析纯编号/JSON/URL query/路径（11 例） |
| `offline-queue.test.js` | `uniapp/utils/offline-queue.js`：离线队列状态机（17 例） |
| `offline-store.test.js` | `uniapp/utils/offline-store.js`：离线存储与补传调度（14 例） |
| `photo.test.js` | `uniapp/utils/photo.js`：照片表单构造与 URL 拼装（5 例） |
| `menu.test.js` | `uniapp/utils/menu.js`：菜单与 Web data-roles 角色过滤对齐（5 例） |
| `request-guard.test.js` | `uniapp/utils/request-guard.js`：请求参数校验、4xx/5xx 分流、响应非空字段判断、超时熔断（5 例） |
| `README.md` | 模块职责、文件清单、运行方式、约束与项目规约 |

## 3. 执行方式
```bash
# 运行全部前端工具单测（Node 内置 node:test，无额外依赖）
npm run test:web

# 单项调试
node --test web-tests/menu.test.js
```
测试通过 `vm` 加载 ESM 源码（去掉 `export` 关键字后在沙箱运行），逐字段断言纯函数返回值。

## 4. 边界约束
1. **纯函数优先**：测试对象为纯逻辑工具，不依赖浏览器/DOM/真实网络，不启动 Flask、不连数据库。
2. **断言精确**：对返回对象逐字段断言，规避 `vm` 跨 realm 原型差异；禁止空测试文件或 `assert True` 占位。
3. **菜单口径一致**：`menu.test.js` 断言 19 项菜单与 Web `data-roles` 过滤结果（管理员 18 / 操作员 12 / 质检员 12 / 企业管理员与企业负责人 19），且 `MENU_ITEMS` 顺序与 Web 侧边栏一一对应；调整菜单须同步测试。
4. **不替代后端测试**：前端单测不涉及后端权限与业务规则，后端由 pytest（1119 项）覆盖；E2E 由 `e2e/`（3 项）覆盖。
5. **同步更新**：新增/修改前端工具或移动端工具函数时，须同步新增或更新对应 `*.test.js`，保证 `npm run test:web` 全绿。

## 5. 验收标准
- `npm run test:web` 67 项全部通过（表增强 10 + 扫码 11 + 离线队列 17 + 离线存储 14 + 照片 5 + 菜单角色 5 + 请求健壮性 5）。
- 新增纯函数工具均有对应单测文件，逐字段断言、无占位用例。
- `python check_all.py` 6/6 PASS（ESLint 前端脚本检查覆盖 `uniapp/`）。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
23 业务蓝图、100 接口、22 表、24 Web 页面、1119 项 pytest、67 项前端工具单测、3 项 E2E、覆盖率 89.11%；FR-01～FR-24、BR-01～BR-05。

## 按需加载
- 新增/改前端或移动端工具函数前：`web-tests/README.md`、`review/code-review.md` L1；涉及权限菜单时同步 `uniapp/utils/menu.js` 与 `web-tests/menu.test.js`。
