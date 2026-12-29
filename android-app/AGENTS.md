# android-app/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充安卓打包工程目录专属约束，根文件规则全部继承生效；移动端页面源码规约见 `uniapp/AGENTS.md`。

## 1. 目录用途
将 `uniapp/` 源码编译为 H5、再由 Capacitor 6.2.4 封装为安卓 WebView 外壳，产出 `release/android/ColdTrace.apk`。安卓端为 Web 镜像版移动端：只调用 Flask Web 后端接口，不依赖 ColdTrace.exe 桌面程序，不含离线演示/模式选择页；服务地址内置，用户无需填写。

## 2. 包含文件
| 文件/目录 | 说明 |
| --- | --- |
| `capacitor.config.json` | Capacitor 配置：`appId=com.coldtrace.app`、`webDir=www`、`appServerUrl` 内置服务地址、明文与混合内容放行 |
| `package.json` / `package-lock.json` | Capacitor 精确版本依赖（6.2.4）与 npm 脚本（`build:web`/`sync`/`build:apk`） |
| `tools/build_web.py` | 同步 `uniapp/` → 注入 `appServerUrl` → 编译 H5 → 覆盖 `www/` |
| `uniapp-build/` | Vite 5.2.8 + `@dcloudio/vite-plugin-uni` 编译工程（`src/` 为同步源码、`dist/build/h5-<stamp>-<n>/` 为带时间戳产物） |
| `www/` | Capacitor 的 `webDir`，H5 编译产物（非交付物，构建生成） |
| `android/` | Capacitor Android 工程：Gradle 配置、`AndroidManifest.xml`、`app/src/main/`（Java 壳、图标 `res/mipmap-*`、splash）、`assets/public/`（Web 资源） |
| `history/` | 历史精简版与全量对齐版源码与旧 APK 备份（不参与当前构建） |

## 3. 执行方式
```bash
# 1) 同步 uniapp/ 源码、注入内置地址并编译 H5 到 www/
python android-app/tools/build_web.py

# 2) 同步 www/ 到 Capacitor Android 工程（沙箱下需清空 NODE_OPTIONS）
cd android-app
NODE_OPTIONS="" node node_modules/@capacitor/cli/bin/capacitor sync android

# 3) 构建 Debug APK，产物在 android/app/build/outputs/apk/debug/app-debug.apk
cd android && ./gradlew assembleDebug --no-daemon
# 复制到发布目录：cp .../app-debug.apk release/android/ColdTrace.apk
```
依赖工具链：Node 20+、JDK 17、Android SDK 34（见 `android/local.properties`）。`appServerUrl` 由 `build_web.py` 注入到 `uniapp-build/src/utils/config.js` 的 `BUILTIN_BASE_URL`。

## 4. 边界约束
1. **服务地址内置**：真机部署时 `appServerUrl` 指向电脑局域网 IP（当前 `http://192.168.118.150:5000`），配套后端 `cold_chain/config/config.ini` `[server] host=0.0.0.0`、手机与电脑同一 WiFi、防火墙放行；换网络/电脑 IP 后修改 `capacitor.config.json` 的 `appServerUrl` 并重新打包。
2. **编译产物目录隔离**：`vite.config.js` 设 `emptyOutDir=false`，`build_web.py` 用 `UNI_OUTPUT_DIR` 每次输出到带时间戳的新目录，避免沙箱下清理旧目录触发批量删除保护；重建 `www/` 前须先停掉占用进程。
3. **权限与业务不变**：菜单按 Web `data-roles` 分角色显隐（管理员 18 / 操作员 12 / 质检员 12 / 企业管理员与企业负责人 19），权限由后端 `check_permission` 统一管控（1003）；不新增后端接口、不改动三态/滞环/质检备注规则。
4. **构建链路坑位**：本沙箱下 COM 组件调用与批量删除会被拦截，Capacitor 同步须用 `NODE_OPTIONS="" node node_modules/@capacitor/cli/bin/capacitor sync android`；Gradle `CompressAssetsWorkAction` 首次偶发失败，重试即可。
5. **交付边界**：只交付最新 APK 与必要打包配置；`node_modules/`、`.gradle/`、`android/app/build/`、`www/`、`uniapp-build/dist/`、`history/` 不入库。

## 5. 验收标准
- `python android-app/tools/build_web.py` 成功，内置地址正确注入，`www/` 无旧地址残留。
- `capacitor sync android` 与 `gradlew assembleDebug` 成功，APK 包内 `assets/public/` 含全部 26 页面 chunk、`index.html` 指向本次新 chunk、`capacitor.config.json` 含当前 `appServerUrl`。
- 无头 Chromium 390×844 / 320×568 回归：五角色菜单数 18/12/12/19/19 与 Web 一致；18 个业务页面横向溢出均为 0、无 JS 报错；输入框外框 50px、内部 input 25px ≥ 行高 ≥ 字号。
- `npx eslint "uniapp/**/*.vue" "uniapp/**/*.js"` 通过；`npm run test:web` 67 项通过；`check_all.py` 6/6 PASS。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
后端 23 业务蓝图、100 接口、22 表、24 Web 页面；移动端 26 页面（Web 镜像版，与 Web 24 页面一一对应 + 工作台 + 游客预览）；1119 项 pytest、67 项前端工具单测、3 项 E2E、覆盖率 89.11%；FR-01～FR-24、BR-01～BR-05。

## 按需加载
- 改页面或请求层前：`uniapp/AGENTS.md`、`docs/移动端设计说明.md`、`review/code-review.md` L1；涉及权限/上传/网络时加载 `review/security-review-checklist.md`。
- 打包与真机部署说明：`docs/桌面与安卓应用打包说明.md`。
