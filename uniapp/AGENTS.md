# uniapp/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充 UniApp 移动端目录专属约束，根文件规则全部继承生效。

## 本目录特有约束
1. 存放 UniApp 移动端 Vue3 页面源码，本项目不做真机打包交付，仅交付源码。
2. 前端请求统一封装（`utils/request.js`），后端接口以 `docs/api.md` 为准，接口字段不能私自修改。
3. Vue 组件使用 Vue 规范，变量命名遵循 `snake_case` / `PascalCase` 约定；不引入无关第三方组件。
4. 本目录不写后端业务逻辑，数据请求全部调用后端已开放接口。
5. 移动端仅服务质检员角色（7 个页面：登录、批次、温湿度曲线、告警、质检、溯源、阈值只读），不含后台管理功能；业务规则（如质检备注强制 5001）与 Web 端保持一致。
6. 路线 A 深度功能：扫码质检（`utils/scan.js` + 接口 70）、离线缓存队列（`utils/offline-queue.js` / `offline-store.js`，复用 `POST /api/quality-checks`，不新增后端接口与表）、质检照片上传（`utils/photo.js` + 接口 71/72）。

## 当前基线口径
- 后端 19 个业务蓝图、77 个 HTTP 接口、18 张数据表；前端工具单测 57 例（含扫码 11、离线 17+14、照片 5）；`npm run test:web` 运行。

## 按需加载
- 修改本目录代码前加载：`docs/移动端设计说明.md`、`review/code-review.md` 第 1～2 节（L1）；涉及权限/上传/网络请求时加载 `review/security-review-checklist.md`。
- 提交前保证 `python check_all.py` 6/6（需同步更新 `web-tests/` 对应的工具单测）。
