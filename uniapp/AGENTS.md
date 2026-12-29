# uniapp/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充 UniApp 移动端目录专属约束，根文件规则全部继承生效。

## 本目录特有约束
1. 存放 UniApp 移动端 Vue3 页面源码；可经 `android-app/tools/build_web.py` 编译为 H5 并由 Capacitor 封装为安卓 APK（`release/android/ColdTrace.apk`）。
2. 前端请求统一封装（`utils/request.js`），后端接口以 `docs/api.md` 为准，接口字段不能私自修改。
3. Vue 组件使用 Vue 规范，变量命名遵循 `snake_case` / `PascalCase` 约定；不引入无关第三方组件。
4. 本目录不写后端业务逻辑，数据请求全部调用后端已开放接口。
5. 移动端为 **Web 镜像版**（26 个页面，与 Web 管理端 24 页面一一对应，另加工作台与游客预览），不做功能删减：登录页 1:1 复刻 Web 管理端登录页（渐变背景、白卡片、蓝色主按钮、user/lock 图标、双模式 tab 与底部入口），**移除服务器地址输入框与「移动端适合现场快速查看、质检上报……」提示文字**；服务地址内置于打包配置 `android-app/capacitor.config.json` 的 `appServerUrl`，由 `build_web.py` 注入 `utils/config.js` 的 `BUILTIN_BASE_URL`，`utils/request.js` 直接读取，用户无需填写。菜单 19 项与 Web 侧边栏 18 项 + 通知铃铛一一对应，前端按 Web `data-roles` 规则控制角色菜单显隐（管理员 18 / 操作员 12 / 质检员 12 / 企业管理员与企业负责人 19，企业角色继承），同一账号在安卓端与 Web 端可访问功能一致；权限完全由后端 `check_permission` 统一管控（1003）；全部角色均可登录。产品定位为 Web 镜像客户端，主打质检员现场作业，同时支持全部角色完整操作；业务规则（如质检备注强制 5001）与 Web 端一致。历史精简版与全量对齐版源码与 APK 备份于 `android-app/history/`。
6. 路线 A 深度功能：扫码质检（`utils/scan.js` + 接口 70；H5/APK 环境无原生扫码 API，条件编译提示手动输入，APP-PLUS 保留 `uni.scanCode`）、离线提交缓存队列（`utils/offline-queue.js` / `offline-store.js`，复用 `POST /api/quality-checks`，不新增后端接口与表）、质检照片上传（`utils/photo.js` + 接口 71/72）。
7. 启动流程：`pages.json` 首页为登录页（不再有离线演示/连接桌面服务模式选择页）；服务地址内置于打包配置 `capacitor.config.json` 的 `appServerUrl`，不提供地址输入框、不读写本地 `cc_base_url`；移动端只对接 Flask Web 后端接口（企业注册 `POST /api/enterprise/register`、员工邀请码注册 `POST /api/enterprise/employee-register`，复用现有接口 78/79），不依赖 ColdTrace.exe 桌面程序、不含离线演示包。

## 当前基线口径
- 移动端 26 个页面（Web 镜像版，与 Web 24 页面一一对应 + 工作台 + `pages/guest-preview/guest-preview.vue` 游客预览）；H5 编译工程 `android-app/uniapp-build/`（Vite 5.2.8 + `@dcloudio/vite-plugin-uni` 3.0.0-5030920261208003），编译产物 `android-app/www/` 由 `android-app/tools/build_web.py` 生成（内置服务地址来自 `capacitor.config.json` appServerUrl）；后端 23 个业务蓝图、100 个 HTTP 接口、22 张数据表；前端工具单测 67 例（含扫码 11、离线 17+14、照片 5、全量菜单映射 5、请求健壮性内部校验 5）；`npm run test:web` 运行。全局弹性流式布局（杜绝横向滚动、登录一屏展示）、`utils/request-guard.js` 请求内部健壮性校验与超时熔断、`App.vue` + `adjustResize` 输入法弹出自动定位。历史精简版与全量对齐版备份于 `android-app/history/`。

## 按需加载
- 修改本目录代码前加载：`docs/移动端设计说明.md`、`review/code-review.md` 第 1～2 节（L1）；涉及权限/上传/网络请求时加载 `review/security-review-checklist.md`。
- 提交前保证 `python check_all.py` 6/6（需同步更新 `web-tests/` 对应的工具单测）。
