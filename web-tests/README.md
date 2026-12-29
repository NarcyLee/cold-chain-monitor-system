# web-tests 前端工具单元测试模块

## 1. 模块职责

`web-tests/` 使用 Node 内置 `node:test`（无需额外依赖）对纯前端工具与移动端工具函数做单元测试，共 **67 例**，可用 `npm run test:web` 运行。

## 2. 目录内文件清单及作用

| 文件 | 覆盖对象与用例数 |
| --- | --- |
| `table-enhance.test.js` | `static/js/table-enhance.js`：CSV 转义、稳定排序、数值列、关键字过滤（10 例） |
| `scan-quality.test.js` | `uniapp/utils/scan.js`：扫码解析纯编号/JSON/URL query/路径（11 例） |
| `offline-queue.test.js` | `uniapp/utils/offline-queue.js`：离线队列状态机（17 例） |
| `offline-store.test.js` | `uniapp/utils/offline-store.js`：离线存储与补传调度（14 例） |
| `photo.test.js` | `uniapp/utils/photo.js`：照片表单构造与 URL 拼装（5 例） |
| `menu.test.js` | `uniapp/utils/menu.js`：菜单与 Web data-roles 角色过滤对齐（5 例） |
| `request-guard.test.js` | `uniapp/utils/request-guard.js`：请求参数校验、4xx/5xx 分流、响应非空字段判断、超时熔断（5 例） |

## 3. 对外暴露的能力

- 通过 `vm` 加载前端/移动端模块并逐字段断言；运行命令 `npm run test:web`。

## 4. 关键约束与核心规则

- **纯函数优先**：测试目标为纯逻辑工具，不依赖浏览器/DOM/真实网络。
- **断言精确**：对返回对象逐字段断言（规避 vm 跨 realm 原型差异）。
- **不替代后端测试**：前端单测不涉及后端权限与业务规则，后端由 pytest 覆盖。

## 5. 项目规约（工程规范）

**加载时机**：新增/修改前端工具或移动端工具函数时加载本节。

- **命名规范**：文件名 `<模块>.test.js`；测试函数 `test_*`；与 `web-tests` 工具源码一一对应。
- **同步口径**：新增用例数须同步 `README.md`、`AGENTS.md`、`docs/test.md`（当前 67 例）。
- **评审与基线**：按需加载 `review/code-review.md` L1；提交前 `python check_all.py` 6/6 与 `npm run test:web` 全通过。