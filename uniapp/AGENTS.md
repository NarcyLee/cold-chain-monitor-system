# uniapp/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充 UniApp 移动端目录专属约束，根文件规则全部继承生效。

## 本目录特有约束
1. 存放 UniApp 移动端 Vue3 页面源码；可经 `android-app/tools/build_web.py` 编译为 H5 并由 Capacitor 封装为安卓 APK（`release/android/ColdTrace.apk`）。
2. 前端请求统一封装（`utils/request.js`），后端接口以 `docs/api.md` 为准，接口字段不能私自修改。
3. Vue 组件使用 Vue 规范，变量命名遵循 `snake_case` / `PascalCase` 约定；不引入无关第三方组件。
4. 本目录不写后端业务逻辑，数据请求全部调用后端已开放接口。
5. 移动端仅服务质检员角色（10 个页面：登录、企业注册、员工邀请码注册、游客预览、批次、温湿度曲线、告警、质检、溯源、阈值只读），不含后台管理功能；业务规则（如质检备注强制 5001）与 Web 端保持一致。登录页底部同时提供企业注册、员工邀请码注册、游客预览三个入口；游客预览页仅展示静态示例，不调用任何接口。
6. 路线 A 深度功能：扫码质检（`utils/scan.js` + 接口 70；H5/APK 环境无原生扫码 API，条件编译提示手动输入，APP-PLUS 保留 `uni.scanCode`）、离线提交缓存队列（`utils/offline-queue.js` / `offline-store.js`，复用 `POST /api/quality-checks`，不新增后端接口与表）、质检照片上传（`utils/photo.js` + 接口 71/72）。
7. 启动流程：`pages.json` 首页为登录页（不再有离线演示/连接桌面服务模式选择页）；登录页与注册页保存服务器地址到本地存储 `cc_base_url`，移动端只对接 Flask Web 后端接口（企业注册 `POST /api/enterprise/register`、员工邀请码注册 `POST /api/enterprise/employee-register`，复用现有接口 78/79），不依赖 ColdTrace.exe 桌面程序、不含离线演示包。

## 当前基线口径
- 移动端 10 个页面（含 `pages/guest-preview/guest-preview.vue` 游客预览）；H5 编译工程 `android-app/uniapp-build/`（Vite 5.2.8 + `@dcloudio/vite-plugin-uni` 3.0.0-5030920261208003），编译产物 `android-app/www/` 由 `android-app/tools/build_web.py` 生成；后端 21 个业务蓝图、88 个 HTTP 接口、20 张数据表；前端工具单测 57 例（含扫码 11、离线 17+14、照片 5）；`npm run test:web` 运行。

## 按需加载
- 修改本目录代码前加载：`docs/移动端设计说明.md`、`review/code-review.md` 第 1～2 节（L1）；涉及权限/上传/网络请求时加载 `review/security-review-checklist.md`。
- 提交前保证 `python check_all.py` 6/6（需同步更新 `web-tests/` 对应的工具单测）。
