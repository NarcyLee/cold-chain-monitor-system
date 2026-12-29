# 冷链两段溯源监测系统 开发指引（AGENTS.md）

## 1. 文件定位

本文件是仓库的开发指引入口，面向参与本项目的开发者，统一说明项目边界、脚本命令、开发约束、测试清单、预期样例、编码规范与禁止事项。所有开发行为以本文件与 `docs/` 下的正式文档为准；文档之间术语、功能名称、技术栈与角色名称逐字一致。

当前版本已完成 Web 管理端全功能与自动化测试：后端分层骨架、核心业务规则、数据库脚本、Web 前端页面（含批次生命周期看板）与全套文档均已就绪；后续迭代仅在人工授权后扩展新业务模块。

---

## 2. 项目边界

### 2.1 纳入范围

- Web 管理端 13 项功能（FR-01～FR-13），全部可演示；FR-05 含只读生命周期看板（状态分布、状态时间线、筛选分页，联动溯源与操作日志，不改三态、不新增流转业务）。
- 例外（已人工确认授权）：FR-14 冷链设备台账为商业化增值模块（设备档案、校准到期、采集质量、按批次反查），面向付费场景设计、解决生鲜冷链真实痛点；管理员维护、其余角色只读，不开放原始数据人工录入、不编造商业化落地案例。
- 例外（已人工确认授权）：FR-15 统计报表中心为授权增值模块（经营概览、按品类/冷库/状态/告警/质检分组统计、批次新建趋势），全部角色只读、纯聚合查询复用现有表，不新建表、不改变任何业务状态与原始数据；新增 3 个只读接口（51～53）与 1 个页面。
- 例外（已人工确认授权）：FR-16 操作日志审计分析为授权增值模块（审计概览、分组分布、异常行为检测：高频登录失败/越权访问/敏感权限操作/非工作时段操作），仅系统管理员可访问、基于 t_operation_log 只读聚合，不改日志表结构、不改原有日志接口；新增 3 个管理员只读接口（54～56）与 1 个页面。
- 例外（已人工确认授权）：FR-17 站内通知中心增强为授权增值模块，在 t_notification 末尾追加 category/priority/read_at 三字段（原 9 字段定义不变），新增 3 个接口（57 v2 列表、58 统计、59 一键已读），告警推送归类 alarm/high，通知不支持物理删除、仅标记已读；P10 页面增强。
- 例外（已人工确认授权）：FR-18 数据字典与参数配置为授权增值模块，新建 t_data_dict/t_system_config 两张表（不改已有表），字典仅术语展示、参数仅展示与维护，均不接入业务判定逻辑，不改变业务规则与既有业务接口；新增 7 个接口（60～66）与 P16 页面。FR-19 API 网关层为授权增值模块，是请求进入业务蓝图之前的统一前置拦截层（请求追踪/IP 黑名单/全局限流/请求体大小/安全响应头/访问日志），不改动任何现有业务接口与蓝图路由、fail-open 不阻断业务；新增管理接口 67～68（仅管理员只读）、P17 页面与 t_gateway_access_log 表。FR-20 全链路溯源报告 PDF（路线 C）为新增导出能力，复用现有 22 张表不建新表、不改动接口 43 质检报告，新增接口 69（管理员+操作员可导出，质检员 1003）与溯源页导出按钮。
- 例外（已人工确认授权）：FR-22 校准提醒与设备维保工单为授权增值模块，承接 FR-14 设备台账与 FR-17 站内通知能力，新增独立维保工单表 `t_maintenance_order`（与 `t_equipment.maintenance_record` 维保摘要字段明确区分、互不覆盖），保留接口 48 `calibration_due` 到期逻辑不改动；新增 5 个接口（73～77）、错误码 7003～7005 与 P26 页面。维保工单为「维保申请 + 维保结果合一」：操作员可新建工单（填写设备与异常描述，状态固定待审核）但不能填写维保结果、不能审核办结；管理员可审核（办结时填写维保内容/结果/维保时间/维保人/下次校准时间并联动回写设备校准信息、清除逾期标记，或填写审核意见驳回）；列表/详情对管理员与操作员只读（质检员无入口），校准到期前按（接收人+标题+内容）去重推送 system/high 站内通知；不改变批次三态、滞环判定与质检备注强制规则。
- 后端分层代码、100 个 HTTP 接口（原 50 个含看板接口 40～42、质检报告 PDF 接口 43、设备台账接口 44～50；授权新增统计报表 51～53、审计分析 54～56、通知增强 57～59、字典与配置 60～66、API 网关管理 67～68、全链路溯源报告 PDF 69、路线 A 扫码批次查询 70、质检照片上传 71～72、维保工单 73～77、企业多租户/邀请码/个人中心 78～88、手机号验证码登录/企业展示/负责人首次登录强制修改 89～93、批次流转流水线 94～97、车辆温湿度调节申请 98～100）、22 张数据表建表脚本（原 13 张 + FR-18 新增 t_data_dict/t_system_config + FR-19 新增 t_gateway_access_log，FR-21 新增 t_quality_photo，FR-22 新增 t_maintenance_order，FR-23 新增 t_enterprise/t_enterprise_invite，FR-24 新增 t_sms_code，含设备台账 t_equipment）。
- 例外（已人工确认授权）：FR-24 个人中心企业展示 + 手机号验证码登录 + 企业负责人首次登录强制修改为叠加增值模块。t_user 末尾追加可空唯一 `phone` 与 `must_change`（默认 0）两字段，新增 `t_sms_code` 模拟验证码表（课设内部模拟，不接第三方短信，6 位数字 5 分钟有效、一次性消耗、按手机号+场景隔离）；个人中心 GET /api/profile 补充 enterprise_name/has_enterprise/phone/must_change 以区分无企业老账号并支持手机号绑定；新增公开接口 89 发送验证码、90 手机号验证码登录、91 忘记密码重置，受保护接口 92 负责人首次登录强制修改（仅 must_change=1 可调用，否则 9208；完成前其 token 访问业务接口拦截 9207）与 93 绑定手机号；企业注册自动生成的 enterprise_admin 初始账号置 must_change=1，普通员工/质检员/管理员/操作员登录流程不变；新增错误码 9201～9208 与 P23～P24 页面；原有密码登录接口与全部业务规则、租户隔离逻辑不变，原有 886 条 pytest 基线全部通过。
- 例外（已人工确认授权）：FR-23 企业注册 + 邀请码员工注册 + 个人中心为多租户模块。新增 t_enterprise/t_enterprise_invite 两张表与错误码 9101～9111；t_user 增加 enterprise_id/nickname/avatar，全部业务表增加 enterprise_id；新增企业超级管理员角色 enterprise_admin（企业负责人，仅属一个企业，权限仅限本企业、独享生成带有效期邀请码，到期自动失效/单次使用；员工注册须提交企业名 + 邀请码且匹配），平台全局管理员 admin 保留（全量可见，与企业管理员区分）；登录用户 enterprise_id 非空时业务查询/列表/详情/更新自动追加租户过滤，历史老账号 enterprise_id 为空保持兼容；新增 11 个接口（78～88）与 P19～P22 页面；保留批次三态、滞环判定、质检备注强制规则与原有错误码语义，原有 931 条 pytest 基线全部通过。
- 例外（已人工确认授权）：邀请注册自动账号编码规则。企业负责人账号保持自定义（未填沿用 `ent<企业ID>admin` 兼容兜底）；企业管理员、仓库操作员、质检员账号由后端按 `E<企业ID>_<角色标识>_<4位流水号>` 自动生成（ADM/OP/QC），流水号按角色独立存入 `t_enterprise.adm_serial` / `op_serial` / `qc_serial` 三列并分别由行锁事务原子递增、各自从 0001 起算、只增不减、永久不回收（4 位上限 9999，超限 9112），昵称可选且允许重复；不新增接口与数据表，原有权限逻辑不变。
- 独立温湿度仿真脚本（固定随机种子、按需运行、不驻留）。
- 工程化配套：精确版本依赖、虚拟环境、一键初始化、配置抽离、静态校验。
- UniApp 质检员移动端已完成代码开发（Vue3），详见 `docs/移动端设计说明.md`；已交付 Web 镜像版安卓 APK（`release/android/ColdTrace.apk`）。路线 A（UniApp 质检端深度功能）新增：扫码质检（复用接口 70 精确查询批次）、离线缓存（队列状态机：本地缓存/重试/冲突提示/联网补传，复用现有 `POST /api/quality-checks`，不新增后端接口与表）、照片上传（接口 71 上传 inspector / 72 查询 inspector+admin，新增 t_quality_photo 表与错误码 5006～5008，类型白名单/大小上限/安全文件名/uuid 落盘）。扫码解析纯函数 `uniapp/utils/scan.js`、离线队列状态机 `uniapp/utils/offline-queue.js`、存储调度层 `uniapp/utils/offline-store.js`、照片工具 `uniapp/utils/photo.js` 分别由 `web-tests/scan-quality.test.js`（11 例）、`web-tests/offline-queue.test.js`（17 例）、`web-tests/offline-store.test.js`（14 例）、`web-tests/photo.test.js`（5 例）覆盖。

### 2.2 范围外事项

- UniApp 移动端已交付 Web 镜像版安卓 APK（`release/android/ColdTrace.apk`，debug 签名用于课程演示），以源码 + 前端校验（ESLint + eslint-plugin-vue）及 APK 静态/无头浏览器流程验证作为交付依据；如需真机演示，直接安装该 APK 或自行用 HBuilderX 导入编译。
- 不开放温湿度原始数据人工新增或修改入口（原始数据仅由仿真脚本写入）。
- 不引入现代控制理论、状态空间、DDPG 等未学习内容；滞环仅用经典自控继电滞环双阈值概念。
- 不启动长期驻留的仿真定时任务，不对外提供 Web 服务。
- 不擅自增删业务模块，不修改权限边界、滞环规则、质检备注强制规则。
- 例外（已人工确认授权）：FR-13 品类阈值模板管理为明确授权新增的模块 1，含阈值三级优先级演进（批次覆盖 → 品类模板 → 档案兜底）；后续新增仍须人工确认。

---

## 3. 目录结构与脚本命令

后端服务以 `cold_chain/` 为工作目录运行，配置模板位于 `cold_chain/config/`。

| 命令 | 用途 | 工作目录 |
| --- | --- | --- |
| `cp config/config.ini.example config/config.ini` | 复制配置模板（Windows 可手动复制重命名） | `cold_chain/` |
| `python init_env.py` | 一键初始化：建 venv → 精确版本装依赖 → 初始化数据库 → 启动服务 | `cold_chain/` |
| `python init_env.py --init-db` | 仅初始化数据库（执行 `db/schema.sql` 并写入预设数据） | `cold_chain/` |
| `python app.py` | 直接启动 Flask 服务（地址端口从配置读取） | `cold_chain/` |
| `python simulator/simulate_env.py` | 按需生成温湿度数据并写库（独立进程、不驻留） | `cold_chain/` |
| `pip install -r requirements.txt` | 按精确版本安装依赖 | `cold_chain/` |
| `ruff check .` | 代码静态检查 | 仓库根目录 |
| `black --check .` | 格式检查 | 仓库根目录 |
| `isort --check-only .` | 导入排序检查 | 仓库根目录 |
| `python -m pytest` | 运行自动化测试（方案见 `docs/test.md`） | 仓库根目录 |
| `python check_all.py` | 一键汇总校验：依次执行 ruff/black/isort/pytest/eslint/htmlhint，输出 PASS/FAIL 汇总与退出码 | 仓库根目录 |
| `python coverage_report.py` | 生成测试覆盖率报告：终端明细 + `coverage.xml` + `htmlcov/index.html`，支持 `--fail-under` 阈值门禁 | 仓库根目录 |
| `npm run e2e` | 全链路 E2E 测试（mock 后端）：先渲染 Jinja2 模板，再跑 Playwright 登录→建批次→入库→出库→告警→质检→溯源 | 仓库根目录 |
| `npm run test:web` | 前端工具单元测试（Node 内置 node:test，无需额外依赖，67 例）：用 vm 加载 `table-enhance.js` 验证 CSV 转义/排序/过滤/导出纯函数，加载 `scan.js` 验证扫码解析，加载 `offline-queue.js`/`offline-store.js` 验证离线队列状态机与补传调度，加载 `photo.js` 验证照片表单构造与 URL 拼装，加载 `menu.js` 验证菜单与 Web data-roles 角色过滤对齐 | 仓库根目录 |
| `locust -f loadtest/locustfile.py --host http://127.0.0.1:5000` | 接口性能压测（真实 Flask+MySQL）：只读查询为主、告警确认写操作默认关闭；依赖见 `loadtest/requirements-loadtest.txt`，运行说明见 `loadtest/README.md` | 仓库根目录 |
| `curl http://127.0.0.1:5000/metrics` | Prometheus 指标端点（运维可观测，非 /api 业务接口）：请求量/耗时/进行中/业务错误四类指标 | 仓库根目录 |
| `python desktop/build_windows.py` | 构建 Windows 桌面端单文件 `release/windows/ColdTrace.exe`（需 venv 安装 `desktop/requirements-build.txt`）；`ColdTrace.exe --self-test` 自检 | 仓库根目录 |
| `python android-app/tools/build_web.py` | 同步 `uniapp/` Web 镜像版移动端源码、从 `capacitor.config.json` appServerUrl 注入内置服务地址并由 Vite 编译 UniApp H5 输出到 `android-app/www/`（需先安装 `android-app/uniapp-build` 依赖，不改业务源码） | 仓库根目录 |
| `cd android-app && NODE_OPTIONS="" npx cap sync android` | 同步 www 到 Capacitor Android 工程（需 `npm install`；精确版本 Capacitor 6.2.4） | `android-app/` |
| `cd android && ./gradlew assembleDebug --no-daemon` | 构建安卓 Debug APK（需 JDK17 + Android SDK platform 34/build-tools 34.0.0；产物复制到 `release/android/ColdTrace.apk`） | `android-app/android/` |

> 一键汇总校验脚本 `check_all.py` 已提供：运行 `python check_all.py` 一次跑完全部门禁；支持 `--only` / `--skip` / `--list` / `--no-color` 便于答辩演示。覆盖率统计范围与排除规则见 `pyproject.toml` 的 `[tool.coverage.*]`。静态校验规则见根目录 `pyproject.toml`。
>
> E2E 测试为轻量方案：`e2e/` 下用 `page.route` 拦截页面与 `/api`，不启动 Flask、不连 MySQL。首次运行需 `npx playwright install chromium` 下载浏览器内核；`npm run e2e` 自动先渲染模板再执行，包装器 `e2e/run-e2e.mjs` 保证测试通过后进程干净退出。
>
> Web 功能深化（无需授权）：`static/js/table-enhance.js` 为通用表格增强工具，提供本地排序、本页搜索、CSV 导出，纯前端、不调用任何后端接口、不改业务数据；仅在 `<table data-table-enhance>` 声明启用的表格上生效。已接入批次管理、告警管理、设备台账、API 网关、维保工单 5 个页面。前端单测 `web-tests/table-enhance.test.js`（10 例）用 `node --test` 运行。
>
> 压测支撑（无需授权）：`loadtest/` 为独立 Locust 压测目录，目标为真实本地 Flask 服务 + MySQL，不改动业务代码/数据表/100 接口。场景以只读查询为主（看板、告警、温湿度、统计、溯源等），告警确认为唯一写操作且默认关闭（`LOCUST_ENABLE_ALARM_CONFIRM`），登录仅在虚拟用户启动时执行一次。压测前须调大 `config.ini` 的 `login_max_attempts`（大于并发用户数），否则登录被 1006 限流。依赖精确版本 `locust==2.32.10`，详见 `loadtest/README.md`。
>
> 评审与安全材料：`review/` 为分颗粒度、可按需加载的评审规范目录（`README.md` 索引、`project-review-spec.md` 项目评审规范、`code-review.md` 代码评审清单、`doc-consistency-checklist.md` 文档一致性清单、`security-review-checklist.md` 安全评审清单）；根目录 `security-scan-report.md` 为四项静态安全扫描结果（SAST / SCA / 密钥扫描 / 提示词注入）。当前基线：23 业务蓝图、100 接口、22 表、24 页面（移动端 26 页面全量对齐 Web）、1119 项 pytest、67 项前端工具单测、覆盖率 89.11%。
>
> 应用打包层（不改业务规则与接口）：`desktop/` 为 Windows 桌面端启动器与 PyInstaller 构建脚本（单文件 exe 内嵌 Flask 与模板/静态资源；Flask 后台线程启动，主线程以 pywebview 6.2.1 内嵌独立窗体展示登录页（WebView2/EdgeChromium 后端，无浏览器地址栏、不唤起外部浏览器），首次启动自动生成桌面 `ColdTrace.lnk` 快捷方式、重复启动走单实例激活已有窗口、关闭窗口优雅退出 Flask 与私有 MySQL；无配置向导，自动用本机 MySQL 创建私有演示实例并建库建表；后台控制台用于重置演示库与退出，不依赖 tkinter）；`android-app/` 为 **UniApp Web 镜像版移动端 H5（`uniapp/` 源码经 `uniapp-build` 编译）+ Capacitor 6.2.4 外壳**，登录页 1:1 复刻 Web 管理端并移除服务器地址输入框与移动端定位提示，服务地址内置于 `capacitor.config.json` 的 `appServerUrl`（由 `build_web.py` 注入 `utils/config.js`，用户无需填写）；26 页面与 Web 管理端 24 页面一一对应、页面字段与操作能力对齐 Web（保留质检扫码/离线/照片增强），菜单 19 项与 Web 侧边栏 + 通知铃铛一一对应并按 Web `data-roles` 规则分角色显隐（管理员 18 / 操作员 12 / 质检员 12 / 企业管理员与企业负责人 19，企业角色继承）；权限由后端 `check_permission` 统一管控（1003），同一账号安卓与 Web 可访问功能一致；管理员、企业负责人、企业管理员、操作员、质检员全部角色可登录，企业负责人首次登录须改账号名与密码；主打质检员现场作业并支持全部角色完整操作；登录页含账号密码、手机号验证码登录、忘记密码及企业/员工注册、游客预览入口；个人中心展示企业信息并支持手机号绑定、昵称与头像；仅对接 Flask 后端接口、后端权限校验与 pytest 基线完全保留，已移除离线演示/连接桌面服务模式选择页与离线 Mock；启用 CapacitorHttp 原生桥避免改动后端 CORS，Manifest 允许局域网明文 HTTP；历史精简版与全量对齐版源码与 APK 备份于 `android-app/history/`，当前产物位于 `release/`（已 gitignore）。详见 `docs/桌面与安卓应用打包说明.md`。

---

## 4. 开发约束（核心，必须遵守）

1. **滞环判定返回枚举**：滞环判定函数返回 `NONE / TRIGGER / RELEASE`（以《详细设计说明书》5.1 为准），不得返回布尔值；断言按枚举比对。
2. **告警确认原子更新**：必须使用
   `UPDATE t_alarm SET status='confirmed', confirmed_by=?, confirmed_at=? WHERE id=? AND status='pending'`，
   按受影响行数判定成功（0 行返回 `4004`）；严禁"先查后改"，避免竞态。
3. **浮点比较容差**：温湿度浮点比较不得直接使用 `==`，允许极小误差 `epsilon=1e-6`，避免临界值误判。
4. **固化参数**：`seed=20261201`、采样间隔 `5s`、看板最近 `20` 条、前端 `3s` 刷新、token 有效期 2 小时，均写入配置文件，不散落硬编码。`init_env` 内置预设账号、冷库、车辆、批次基础数据。
5. **幂等与日志分层**：`t_env_data` 建联合唯一索引 `(batch_no, recorded_at)` 兜底重复上报幂等；业务操作日志写入 MySQL `t_operation_log`，系统报错日志落本地日志文件（相对路径）。
6. **异常统一**：`BusinessError` 携带 `code` / `http_status` / `message`，`http_status` 由统一映射表按 code 赋值，各模块不得自行指定。
7. **权限错误码口径**：`1003` 通用权限不足，`3008` / `5005` 为业务细分权限拦截，三者同属认证权限类；越权访问统一写日志。
8. **预置账号密码**：`init_env.py` 的预置账号已调用 `auth_service.hash_password()`（werkzeug 带盐哈希）写入，**不得写明文或使用简单 `hashlib` 哈希**；后续新增账号相关逻辑须沿用该方法。
9. **阈值来源（三级优先级）**：告警判定阈值按【批次覆盖 → 品类模板 → 档案兜底】解析——批次覆盖字段（`override_*`）最优先；其次按 `template_id`/`category` 命中的品类阈值模板；最后按批次阶段从档案读取（仓储段取冷库、转运段取车辆）。解析结果 `threshold_source` 逐字段标注来源；配置默认值仅用于初始化与仿真，不得在判定代码中写死数值。
10. **数据安全**：数据库操作一律使用参数化查询，禁止拼接 SQL；敏感凭据通过环境变量或本地 `config.ini` 注入，不入库。
11. **品类阈值模板唯一性**：`t_threshold_template.category` 建唯一索引，新增/改品类重复返回 `3013`（409）；引用不存在的模板返回 `3012`（404）。模板与批次覆盖阈值同样须满足 L < H（3003），浮点比较用 EPSILON。

---

## 5. 测试清单

测试方案与用例设计见 `docs/test.md`；自动化 pytest 用例已落地于 `cold_chain/tests/`（1119 项，含 `test_api_integration.py` 的 50 接口集成测试 72 项、`test_statistics.py` 统计报表 19 项、`test_audit.py` 审计分析 22 项、`test_notification_enhanced.py` 通知增强 23 项、`test_dictionary_config.py` 字典与配置 23 项、`test_gateway.py` 网关 23 项、`test_property_based.py` 属性测试 9 项、`test_trace_report.py` 溯源报告 12 项、`test_metrics.py` 指标埋点 11 项、`test_struct_logging.py` 结构化日志 11 项、`test_alembic.py` 数据迁移 10 项、`test_docker_deploy.py` 部署配置 10 项、`test_quality_photo.py` 质检照片上传 15 项、`test_maintenance.py` 维保工单 34 项、`test_tenant.py` 企业多租户/邀请码/个人中心 52 项、`test_sms_auth.py` 手机号验证码/首次登录强制修改 45 项、`test_dispatch.py` 批次流转流水线 23 项、`test_enterprise_rbac.py` 企业成员邀请与角色权限 80 项、`test_account_code.py` 邀请注册自动账号编码 13 项、`test_plate_dispatch.py` 车牌号绑定与温湿度区间筛选 21 项、`test_vehicle_adjustment.py` 车辆温湿度调节申请 23 项）。重点覆盖：

| 类别 | 覆盖点 |
| --- | --- |
| 滞环告警 | 五分支判定、温度/湿度独立、`epsilon` 临界值、阈值组大小关系 |
| 阈值三级优先级 | 批次覆盖 > 品类模板 > 档案兜底、逐字段来源标注、混合来源非法（3003）、模板重复（3013）、不存在（3012） |
| 权限校验 | 三角色隔离、未登录拦截、越权返回 `1003` 并留日志 |
| 质检规则 | 有未处理告警且判合格时备注强制（`5001`）、不合格备注非强制 |
| 批次溯源 | 五类数据按 `batch_no` 聚合、缺失数据以空结果展示 |
| 批次看板 | 三态分布统计（缺失补零）、时间线合并与时间过滤、筛选分页、状态白名单（1001）、批次不存在（3005）、全角色只读 |
| 质检报告 PDF | PDF 字节流（%PDF 头、内嵌 STSong 中文字体）、BytesIO 内存生成不落地、批次不存在（3005）、缺批次编号（1001）、质检员越权（1003） |
| 并发与幂等 | 告警原子确认（0 行返回 `4004`）、重复上报唯一索引兜底 |
| 统计报表（FR-15） | 三态/告警类型/质检结论缺失补零、合格率计算、浮点归一化、维度白名单（1001）、时间复用报表口径（4002）、参数化防注入、三角色只读、接口 51～53 分发 |
| 审计分析（FR-16） | 概览计数、小时补零、分组分发、异常分级（高频登录失败阈值 3/越权/敏感权限/非工作时段）与排序、维度白名单（1001）、时间口径（4002）、参数化防注入、仅管理员可访问（1003）、接口 54～56 |
| 通知增强（FR-17） | 新字段分流写入与原 7 参数兼容、user_id 强制隔离、分类/优先级白名单（1001）、统计补零、一键已读写 read_at、告警推送归类 alarm/high、本人隔离、接口 57～59 |
| 字典与配置（FR-18） | 参数化 WHERE、白名单更新、必填校验、重复 8001/不存在 8002、启用状态与值类型白名单（1001）、查询三角色只读/维护仅管理员（1003）、接口 60～66 |
| API 网关（FR-19） | 追踪 ID 生成/透传、IP 黑名单 9002（403）、请求体超限 9001（413）、全局限流 1006（复用）、安全响应头、访问日志只记元数据、配置 fail-open、非 /api 放行、总开关关闭全透明、网关内部异常放行、接口 67/68 仅管理员（1003） |
| Web 功能深化 | 表格增强工具 `table-enhance.js` 纯函数（CSV 转义、稳定排序、数值列、关键字过滤、端到端导出）10 例；不调用后端接口、不改业务数据 |
| 压测支撑 | `loadtest/locustfile.py`：1 用户类 9 任务（权重和 26），只读为主、告警确认默认关闭；语法/静态检查通过、`locust --list` 可加载，真实压测需 Flask+MySQL 与调大登录限流 |
| 属性测试（hypothesis） | `test_property_based.py` 9 项：滞环三态不变量、epsilon 边界、非法阈值恒抛 3003、极值、乱序序列确定性、阈值三级优先级与来源标注；100 样例/属性，monkeypatch 隔离写库 |
| 溯源报告 PDF（路线 C） | `test_trace_report.py` 12 项：PDF 字节流/CJK 字体/文件名/5004/1001/审计日志，接口 69 响应头/权限白名单/参数透传/错误映射，接口 43 仍独立注册 |
| 指标埋点（路线 B-1） | `test_metrics.py` 11 项：四指标定义/标签/导出文本、埋点函数 fail-open、钩子计数平衡、/metrics 端点、异常不阻断业务 |
| 结构化日志（路线 B-2） | `test_struct_logging.py` 11 项：JSON 字段/请求 ID 绑定/异常栈/无上下文降级/fail-open、分级落盘 handler 挂载、幂等、bad path 降级 |
| 数据迁移（路线 B-3） | `test_alembic.py` 10 项：ini 配置无硬编码连接串、基线 head 唯一、upgrade/downgrade 为 no-op 不产 DDL、DSN 动态构造、配置异常 fail-open |
| 部署配置（路线 B-4） | `test_docker_deploy.py` 10 项：Dockerfile 指令/密钥不入库、compose 两服务+环境变量注入+健康检查、dockerignore 排除敏感项、env 模板、配置覆盖机制 |
| 扫码批次查询（路线 A-1） | `test_batch_lookup.py` 9 项：批次编号必填/限长（1001）、去空白、复用 get_batch_by_no、成功仅返回精简字段、批次不存在（3005）、非法编号不触达 model、接口 70 参数透传/三角色只读白名单/错误映射 |
| 前端扫码工具（路线 A-1） | `web-tests/scan-quality.test.js` 11 例：纯编号/JSON/URL query/URL path 解析、空值与超长回退、相关性验证、路径编码、批次信息归一化（逐字段断言规避 vm 跨 realm 原型差异） |
| 离线队列状态机（路线 A-2） | `web-tests/offline-queue.test.js` 17 例：状态转换（pending→submitting→done/failed/conflict）、错误分类（网络/5xx/限流可重试，业务错误冲突）、指数退避封顶、崩溃恢复（submitting→pending）、到期筛选、汇总清理；`web-tests/offline-store.test.js` 14 例：storage 读写容错、入队容量上限、补传成功清理、可重试失败退避、业务冲突不自动重试、手动重试/删除 |
| 离线缓存（路线 A-2） | UniApp 本地缓存（`cc_quality_offline_queue`）持久化质检队列，复用现有 `POST /api/quality-checks` 不新增后端接口/表；网络异常入队、联网恢复 `onNetworkStatusChange` 自动补传、冲突提示与手动重试，前端用 vm 加载 ESM 模块逐字段断言 |
| 质检照片上传（路线 A-3） | `test_quality_photo.py` 15 项：dto 批次编号必填/check_id 可选、类型白名单（5006）、大小上限（5007）、批次不存在（3005）、安全文件名（uuid 不含原始路径）、落盘+元数据存档、查询透传、照片不存在（5008）、接口 71 上传仅 inspector / 72 查询 inspector+admin 白名单与错误映射；新增 t_quality_photo 表与错误码 5006～5008 |
| 前端照片工具（路线 A-3） | `web-tests/photo.test.js` 5 例：表单构造、扩展名预校验（修正 `in` 对数组判索引的 bug）、photoUrl 仅取末段文件名防路径穿越；`request.js` 增 upload 封装（Bearer token + code 分流） |
| 企业多租户/邀请码/个人中心（FR-23） | `test_tenant.py` 52 项：DTO 校验、企业注册自动建管理员（9101/2004）、邀请码生成仅绑定企业（9108）与一次性消耗（9103/9104/9105）、员工注册企业名称一致性校验 9111 与归属企业及角色、成员跨企业 9109、禁止改自身角色 2005、昵称修改、头像白名单 9106/大小 9107/uuid 安全落盘、model 租户过滤（上下文为空保持原 SQL）、check_permission 写入租户上下文与企业超级管理员 admin 级权限、路由鉴权与错误码映射；新增 2 表、11 接口、P19～P22 页面 |
| 个人中心企业展示/手机号验证码登录/负责人首次登录强制修改（FR-24） | `test_sms_auth.py` 45 项：手机号/验证码/密码/首次修改 DTO 校验（9201/1001）、t_user 手机号列与 t_sms_code 参数化 CRUD、模拟验证码生成与 dev_code/频控 9203/一次性消耗与场景隔离 9204/过期 9205、验证码登录 9206/2002、忘记密码重置、手机号绑定唯一 9202、首次登录强制修改（9207/9208/2004）、check_permission 锁定 must_change=1 用户、个人中心企业展示与老账号区分、企业注册自动生成负责人 must_change=1、路由鉴权与错误码映射；新增 1 表、5 接口、P23～P24 页面 |
| 校准提醒与设备维保工单（FR-22） | `test_maintenance.py` 34 项：dto 申请必填/限长且忽略客户端维保结果与状态、办结必填维保字段与时间归一化（4002）、驳回必填审核意见、查询筛选；service 设备存在性（7001）、申请落库固定待审核且申请人为当前账号、不联动设备、工单不存在（7003）、非待审核状态不可审核（7004）、办结联动回写设备校准信息并写日志、时间先后（7005）、驳回不联动设备、校准到期提醒推送与去重、无到期设备推送 0 条；route 列表/详情管理员+操作员只读、提交申请操作员+管理员系、审核与推送仅管理员系、质检员无入口、7003 映射 404、7005 统一映射 422；新增 t_maintenance_order 表、错误码 7003～7005 与 P18 页面（维保申请 + 维保结果合一），保留接口 48 到期逻辑，不改三态/滞环/质检备注规则 |
| 静态校验 | ruff / black / isort 检查通过；前端 ESLint / htmlhint 通过 |

---

## 6. 预期样例

```json
// 登录成功
{"code": 0, "message": "success", "data": {"token": "..."}}

// 越权访问
{"code": 1003, "message": "权限不足", "data": null}

// 质检合格但存在未处理告警且备注为空
{"code": 5001, "message": "存在未处理告警时，判定合格必须填写备注", "data": null}
```

- 告警触发时按指标写入 `alarm_type`：`temp`（温度）/ `humidity`（湿度），并保存触发值与阈值快照。
- 重复确认已确认告警返回 `4004`，状态不变。
- 仿真固定种子 `seed=20261201`，同一配置下生成数据可复现。

---

## 7. 编码规范

- 分层清晰：表现层 → 应用层 → 业务规则层 → 数据访问层 → 数据层，不跨层调用。
- 命名统一：变量与函数 `snake_case`，类名 `PascalCase`，常量大写 `SNAKE_CASE`。
- 代码添加中文详细注释，便于阅读与答辩讲解。
- 同一业务逻辑仅保留一种实现，由业务规则层统一提供。
- 依赖精确版本（见 `cold_chain/requirements.txt`），使用虚拟环境隔离；配置全部抽离，不硬编码本机路径、数据库地址与密钥。
- 静态校验规则见根目录 `pyproject.toml`（ruff / black / isort）。

---

## 8. 禁止事项

- 禁止擅自新增业务模块或改动需求边界。
- 禁止开放温湿度原始数据人工录入或修改入口。
- 禁止引入超出范围的复杂控制算法。
- Web 端优先：禁止因移动端开发挤占 Web 端（Web 端已完成，移动端为后置补充）。
- 禁止修改权限、滞环、质检备注等已固化业务规则。
- 禁止篡改测试预期或绕过校验；禁止硬编码私有信息。
- 禁止直接向任何远端托管平台推送代码，所有变更须经人工审核。

---

## 9. 文档同步

接口、字段或业务规则发生变更时，必须同步更新所有出现处，至少包括：

- `docs/需求规格说明书.md`、`docs/概要设计说明书.md`、`docs/详细设计说明书.md`
- `docs/可行性分析报告.md`、`docs/数据库设计文档.md`、`docs/proposal.md`
- `docs/api.md`、`docs/error_spec.md`、`docs/config.md`、`docs/部署说明.md`、`docs/test.md`
- `docs/页面规划说明书.md`、`README.md`

`docs/` 下多份文档重复的核心定义与数据表清单是有意保留的一致性锚点，不得按 DRY 原则合并；正因为有意重复，变更时必须同步更新所有出现处。文档与代码不一致视为不达标。
