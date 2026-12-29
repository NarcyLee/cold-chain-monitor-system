# 面向中小生鲜企业的冷链两段溯源监测系统

> 平台名称：**ColdTrace**（Web 管理端界面品牌名）。

一个以生鲜批次为主线的 Web 管理端课程设计项目，贯通"仓储段 + 转运段"的流转记录、温湿度时序数据、告警记录与质检记录，实现全链路可追溯。告警采用经典自动控制中的继电滞环双阈值特性，温度与湿度各自独立判定，互不干扰。

> 当前阶段为仓库上线准备：后端分层代码、核心业务规则、数据库建表脚本、Web 前端页面（Bootstrap + ECharts）、UniApp 质检员移动端与自动化 pytest 用例（1119 项）均已就绪，配套文档齐全；测试方案见 [`docs/test.md`](docs/test.md)。

---

## 1. 项目简介

系统面向中小生鲜企业的冷链管控场景，解决仓储段与转运段数据割裂、异常发现滞后、流转责任难追溯、质检留痕不足等痛点。以全局唯一的生鲜批次编号 `batch_no` 为业务主线，串联以下九项功能：

1. 用户登录与身份校验（密码加密、登录日志、未登录拦截、角色隔离与越权留日志）
2. 账号管理（管理员：新增、分配角色、启用/禁用、重置密码；禁止修改自身角色）
3. 全局操作日志查看（管理员：含操作人、时间、类型、内容、IP，支持检索，只读不可删除）
4. 基础档案管理（管理员：冷库与车辆档案，分别配置温度、湿度两套阈值；另含品类阈值模板管理，支持新建批次自动套用与单独覆盖）
5. 生鲜批次生命周期管理（操作员：新建、入库、出库绑定车辆；管理员可读、质检员只读；含只读生命周期看板：状态分布、状态时间线、筛选分页，联动溯源与操作日志）
6. 温湿度监测（全员只读：独立仿真脚本生成数据，ECharts 实时看板与历史曲线）
7. 滞环告警（温度/湿度独立双阈值判定，类型标记，未处理/已确认，按条件筛选）
8. 质检管理（质检员提交结果，存在未处理告警且判合格时备注强制必填；管理员只读；管理员与操作员可按批次导出质检报告 PDF，内存生成不落地、质检员无导出权限）
9. 溯源查询（全员只读：按批次编号串联展示五类数据，完成两段全链路溯源）
10. 冷链设备台账（FR-14 商业化增值模块：设备档案、校准到期提醒、采集质量统计、按批次反查设备；管理员维护，其余角色只读；面向设备资产管理与合规举证付费场景）
11. 统计报表中心（FR-15 授权增值模块：经营概览、按品类/冷库/状态/告警/质检分组统计、批次新建趋势；全员只读，纯聚合查询复用现有表，不新建表、不改变业务状态）
12. 操作日志审计分析（FR-16 授权增值模块：审计概览、按操作类型/操作人/小时/日分组分布、异常行为审计（高频登录失败、越权访问、敏感权限操作、非工作时段操作）；仅管理员可访问，基于 t_operation_log 只读聚合，不改日志表与原有日志接口）
13. 站内通知中心增强（FR-17 授权增值模块：增强列表按分类/优先级筛选、本人通知统计、一键全部已读；t_notification 末尾追加 category/priority/read_at 三字段（原 9 字段不变），告警推送归类 alarm/high，通知不支持物理删除、仅标记已读）
14. 数据字典与参数配置（FR-18 授权增值模块：新建 t_data_dict/t_system_config 两张表，字典仅枚举术语展示、参数仅配置值展示与维护；查询全员只读、维护仅管理员，不接入业务判定逻辑、不改业务规则与既有业务接口）
15. API 网关层（FR-19 授权增值模块：请求进入业务蓝图前的统一前置拦截层，提供请求追踪、IP 黑名单、全局限流、请求体大小、安全响应头与访问日志；不改动任何现有接口与蓝图路由、fail-open 不阻断业务，管理接口仅管理员只读）
16. Web 功能深化（无需授权：通用表格增强工具提供本地排序、本页搜索与 CSV 导出，纯前端、不调用后端接口、不改业务数据；已接入批次管理、告警管理、设备台账、API 网关 4 个列表页）
17. 接口性能压测支撑（无需授权：`loadtest/` 提供 Locust 压测脚本，目标为真实 Flask+MySQL，只读查询为主、告警确认写操作默认关闭；不改动业务代码、数据表与 100 个接口）
18. 属性测试（无需授权：hypothesis 对滞环判定、温湿度阈值、浮点边界与异常/极值/乱序输入做随机组合不变量验证，9 项属性测试，与确定性单元测试互补）
19. 全链路溯源报告 PDF（路线 C：导出含批次/流转/温湿度/告警/质检/设备的批次追溯报告，接口 69 仅管理员与操作员可导出，复用现有表不建新表，不改动接口 43）
20. Prometheus 指标埋点（路线 B-1：非侵入埋点请求量/耗时/进行中/业务错误四类指标，`/metrics` 运维端点，fail-open 不阻断业务，不改 69 接口/16 表）
21. 结构化日志（路线 B-2：非侵入替换根 logger handler，统一 JSON 格式、绑定请求 ID、按级别分文件落盘，fail-open 不阻断业务，不改 69 接口/16 表）
22. Alembic 数据迁移（路线 B-3：建立版本管理能力，基线 revision 为 no-op 不改 22 张表结构，连接串动态读取不硬编码，fail-open 不接入启动流程）
23. Docker Compose 部署配置（路线 B-4：编排 Flask+MySQL 容器，敏感值经 .env 环境变量注入，不侵入业务代码/表/接口）
24. UniApp 质检端深度功能（路线 A：扫码质检——扫码解析批次编号并精确查询填充，新增接口 70 三角色只读）
25. 离线缓存（路线 A-2：队列状态机本地缓存质检提交，网络异常入队、联网恢复自动补传、冲突提示与手动重试，复用现有 `POST /api/quality-checks`，不新增后端接口与表）
26. 质检照片上传（路线 A-3：新增 t_quality_photo 表与接口 71 上传 inspector/72 查询 inspector+admin、错误码 5006～5008；类型白名单/大小上限/安全文件名落盘，UniApp 拍照与相册选图上传）
27. 校准提醒与设备维保工单（FR-22 授权增值模块：承接 FR-14 设备台账与 FR-17 站内通知，新增 t_maintenance_order 表并采用「维保申请 + 维保结果合一」——操作员可新建工单填写设备与异常描述提交申请（不能填写维保结果/修改审核状态），管理员审核可办结（填写维保内容/结果/维保时间/维保人/下次校准时间并联动回写设备校准信息、清除逾期标记）或驳回（填审核意见）；校准到期前按去重规则自动推送 system/high 站内通知；新增接口 73～77、错误码 7003～7005 与 P26 页面，操作员可申请、管理员审核与推送，列表/详情管理员与操作员只读）
28. 企业多租户/邀请码/个人中心（FR-23：新增 t_enterprise 与 t_enterprise_invite 表，t_user 增加 enterprise_id/nickname/avatar，全部业务表新增 enterprise_id；企业注册自动生成企业超级管理员（enterprise_admin，仅限本企业、独享生成带有效期邀请码，到期自动失效/单次使用）、平台全局管理员 admin 保留且与企业管理员区分、邀请码一次性员工注册（须填写企业名称且与邀请码所属企业一致）、企业成员管理、个人昵称与头像上传；登录用户企业非空时业务查询/详情/更新自动租户过滤，历史老账号 enterprise_id 为空保持兼容；新增接口 78～88、错误码 9101～9111 与 P19～P22 页面）
29. 个人中心企业展示 + 手机号验证码登录 + 企业负责人首次登录强制修改（FR-24：t_user 增加唯一 phone 与 must_change 字段，新增 t_sms_code 模拟验证码表；个人中心展示所属企业名称与企业 ID，区分无企业老账号并支持手机号绑定；课设内部模拟验证码服务支持手机号验证码登录与忘记密码重置；企业注册自动生成的负责人初始账号 must_change=1，首次登录强制修改账号名称与新密码方可进入系统，普通员工/质检员/管理员/操作员登录流程不变；新增接口 89～93、错误码 9201～9208 与 P23～P24 页面）
30. 邀请注册自动账号编码规则（负责人账号自定义；企业管理员/操作员/质检员由后端自动生成 `E<企业ID>_<角色标识>_<4位流水号>` 账号，角色标识 ADM/OP/QC，ADM/OP/QC 流水号按角色独立从 0001 起算、互不占用，持久化只增不减、永久不回收，昵称允许重复；新增错误码 9112，原有权限逻辑与接口路径不变）

角色分为系统管理员、企业超级管理员、仓库操作员、质检员四类，权限在后端强制校验，越权访问拦截并留下日志。

---

## 2. 技术栈

| 层次 | 技术 | 说明 |
| --- | --- | --- |
| 后端 | Python Flask | 分层组织：路由、业务规则、数据访问、公共工具 |
| 数据库 | MySQL | 22 张表（原 13 张含设备台账 t_equipment + FR-18 新增 t_data_dict/t_system_config + FR-19 新增 t_gateway_access_log、FR-21 新增 t_quality_photo、FR-22 新增 t_maintenance_order、FR-23 新增 t_enterprise/t_enterprise_invite、FR-24 新增 t_sms_code），建表 SQL 支持重复执行 |
| 前端 | Bootstrap + ECharts | 管理端页面、温湿度曲线看板与批次生命周期看板；通用表格增强工具提供本地排序/搜索/CSV 导出 |
| 仿真 | 独立 Python 脚本 | 固定随机种子 `20261201`，采样间隔 `5s`，按需运行、不驻留 |
| 认证 | JWT | token 有效期 2 小时，密钥不入库 |
| 依赖管理 | venv + requirements.txt | 精确版本，无模糊范围 |
| 静态校验 | ruff / black / isort | 配置见根目录 `pyproject.toml`；一键门禁见 `check_all.py` |
| 测试 | pytest + pytest-cov + Playwright + hypothesis | 用例已落地（1119 项 pytest，含 50 接口集成测试、统计报表 19 项、审计分析 22 项、通知增强 23 项、字典配置 23 项、API 网关 23 项、属性测试 9 项、溯源报告 12 项、指标埋点 11 项、结构化日志 11 项、数据迁移 10 项、部署配置 10 项、扫码批次查询 9 项、质检照片上传 15 项、维保工单 34 项、企业多租户/邀请码/个人中心 52 项与手机号验证码/首次登录强制修改 45 项、批次流转流水线 23 项、企业成员邀请与角色权限 80 项、邀请注册自动账号编码 13 项、车牌号绑定与温湿度区间筛选 21 项、车辆温湿度调节申请 23 项；3 项 E2E 全链路、67 项前端工具单测），方案见 `docs/test.md`；覆盖率见 `coverage_report.py`；E2E 见 `npm run e2e`；前端单测见 `npm run test:web`；接口压测见 `loadtest/`（Locust）；一键门禁见 `check_all.py` |
| 拓展（可选） | UniApp（HBuilderX） | Web 镜像版移动端（源码交付 + Capacitor APK，登录页 1:1 复刻 Web、服务地址内置、26 页面与 Web 一一对应、页面功能对齐 Web 并按 Web data-roles 分角色显隐菜单，权限由后端管控），不含正式签名打包 |

---

## 3. 目录结构

```text
cold-chain-trace-system/
├── README.md                    # 本文件：仓库门面与快速指引
├── Dockerfile                   # Flask 应用镜像（python:3.11-slim，路线 B-4）
├── docker-compose.yml           # Flask + MySQL 容器编排（健康检查/数据卷/网络）
├── .dockerignore                # 构建上下文排除项（venv/缓存/敏感配置）
├── .env.example                 # 部署环境变量模板（复制为 .env 填真实值）
├── AGENTS.md                    # 开发指引入口：边界、命令、约束、测试与规范
├── security-scan-report.md      # 安全扫描报告：SAST / SCA / 密钥扫描 / 提示词注入（静态）
├── review/                      # 评审规范目录（分颗粒度、可按需加载）
│   ├── README.md                # 评审索引与当前基线锚点
│   ├── project-review-spec.md   # 项目评审规范（原则/时机/角色/缺陷分级/通过标准）
│   ├── code-review.md           # 代码评审清单（L1 提交级 / L2 变更级 / L3 规则级）
│   ├── doc-consistency-checklist.md # 文档一致性评审清单（口径基线与同步矩阵）
│   └── security-review-checklist.md # 安全评审清单（应用/前端/代理/提示词注入）
├── skills/                      # 自编 skill：SKILL.md（文档同步校验开发指引）
├── .codebuddy/                  # CodeBuddy 代理配置：rules/ 规则与 skills/ 技能
├── .gitignore                   # 排除 config.ini / venv / 缓存 / 日志
├── pyproject.toml               # ruff / black / isort / coverage 配置
├── check_all.py                 # 一键校验汇总脚本：ruff/black/isort/pytest/eslint/htmlhint 六项门禁
├── coverage_report.py           # 测试覆盖率报告脚本：term-missing + XML + HTML + 阈值门禁
├── playwright.config.mjs        # Playwright E2E 配置（轻量 mock 后端方案）
├── e2e/                         # 全链路 E2E：模板渲染器 + mock 引擎 + 用例 + 退出包装器
│   ├── render-templates.mjs     # 把 Jinja2 模板渲染为静态 HTML（无需 Flask）
│   ├── mock-backend.mjs         # /api 请求 mock 与状态流转引擎
│   ├── full-flow.spec.mjs       # Playwright 用例：登录→建批次→入库→出库→告警→质检→溯源
│   ├── run-e2e.mjs              # 运行包装器：解析结果、保证测试通过后干净退出
│   └── pages/                   # 渲染后的静态 HTML（脚本生成）
├── web-tests/                   # 前端工具单测（Node 内置 node:test，共 67 例）
│   ├── table-enhance.test.js    # 表格增强工具纯函数测试（10 例）
│   ├── scan-quality.test.js     # 扫码解析纯函数测试（11 例）
│   ├── offline-queue.test.js    # 离线队列状态机测试（17 例）
│   ├── offline-store.test.js    # 离线存储与补传调度测试（14 例）
│   ├── photo.test.js            # 质检照片表单构造/URL 拼装测试（5 例）
│   ├── menu.test.js             # 菜单与 Web data-roles 角色过滤对齐测试（5 例）
│   └── request-guard.test.js    # 请求参数校验/4xx5xx 分流/响应非空判断/超时熔断测试（5 例）
├── loadtest/                    # 接口性能压测（Locust，真实 Flask+MySQL）
│   ├── locustfile.py            # 压测用户行为：只读为主、告警确认可控
│   ├── requirements-loadtest.txt # 压测依赖精确版本（locust==2.32.10）
│   └── README.md                # 压测运行方式、场景、结果说明与污染控制
├── desktop/                     # Windows 桌面端打包层（不改业务代码）
│   ├── launcher.py              # 桌面入口：自动创建私有 MySQL/自动初始化 + 内嵌 Flask 服务 + 后台控制台
│   ├── build_windows.py         # PyInstaller 构建单文件 release/windows/ColdTrace.exe
│   └── requirements-build.txt   # 打包依赖精确版本（pyinstaller==6.16.0）
├── android-app/                 # 安卓端：UniApp Web 镜像版移动端 H5 + Capacitor 6.2.4 外壳（history/ 存历史版本备份）
│   ├── capacitor.config.json    # 应用配置（appId=com.coldtrace.app，webDir=www，启用 CapacitorHttp 原生桥）
│   ├── package.json             # Capacitor 精确版本依赖
│   ├── uniapp-build/            # UniApp H5 编译工程（Vite 5.2.8 + @dcloudio/vite-plugin-uni，src/ 由 uniapp/ 同步）
│   ├── tools/build_web.py       # 同步 uniapp/ 源码 → 编译 H5 → 输出 www/
│   └── android/                 # Capacitor Android 工程（Manifest 已允许局域网明文访问）
├── release/                     # 应用构建产物（本地生成，已 gitignore）
│   ├── windows/ColdTrace.exe    # Windows 桌面端（单文件，约 31 MB）
│   └── android/ColdTrace.apk    # 安卓端安装包（约 5.1MB）
├── cold_chain/                  # 后端服务源码（部署工作目录）
│   ├── app.py                   # Flask 应用入口：加载配置、注册蓝图、异常捕获
│   ├── init_env.py              # 一键初始化：装依赖、建库、启动服务
│   ├── requirements.txt         # 精确版本依赖清单
│   ├── common/                  # 公共层：响应封装、常量、异常码、JWT、日志
│   ├── config/                  # 配置层：config.py、config.ini.example（模板）
│   ├── db/                      # schema.sql：22 张表建表脚本
│   ├── model/                   # 数据访问层：各表读写封装
│   ├── service/                 # 业务规则层：滞环判定、权限、质检备注、溯源等
│   ├── gateway/                 # API 网关前置拦截层：请求追踪/限流/安全头/访问日志（FR-19）
│   ├── metrics/                 # Prometheus 指标埋点：四类指标 + /metrics 运维端点（路线 B-1）
│   ├── logging_config/          # 结构化日志：JSON Formatter + 请求 ID + 分级落盘（路线 B-2）
│   ├── alembic.ini              # 数据迁移配置（脚本位置/版本表，无连接串）
│   ├── migrations/              # Alembic 基线迁移：env.py + versions 基线 no-op（路线 B-3）
│   ├── route/                   # 应用层：23 个业务蓝图，100 个接口（另含页面与静态资源蓝图）
│   ├── simulator/               # 温湿度仿真脚本（独立进程）
│   ├── static/js/table-enhance.js # 通用表格增强工具：本地排序/搜索/CSV 导出（纯前端）
│   └── logs/                    # 本地日志目录（仅保留 .gitkeep）
├── docs/                        # 全套 Markdown 文档（见下方索引）
└── .workbuddy/                  # 会话记忆与工作记录
```

> 说明：后端服务以 `cold_chain/` 为工作目录运行；`config.ini.example` 位于 `cold_chain/config/`，部署时复制为同目录下的 `config.ini`。

---

## 4. 文档索引

| 文档 | 内容 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | 开发指引入口：项目边界、脚本命令、开发约束、测试清单、编码规范、禁止事项 |
| [`docs/research.md`](docs/research.md) | 调研报告：背景、同类方案对比、四维可行性、技术选型、范围边界 |
| [`docs/可行性分析报告.md`](docs/可行性分析报告.md) | 独立可行性分析报告（技术/经济/操作/进度） |
| [`docs/proposal.md`](docs/proposal.md) | 方案设计：五层架构、模块职责、业务数据流、规则判定逻辑 |
| [`docs/plan.md`](docs/plan.md) | 实施计划：WBS、里程碑、RePPIT 实现步骤、验收标准 |
| [`docs/需求规格说明书.md`](docs/需求规格说明书.md) | FR-01～FR-24、BR-01～BR-05、NFR-01～NFR-11 |
| [`docs/概要设计说明书.md`](docs/概要设计说明书.md) | 总体架构、模块划分、接口设计、业务规则概要策略 |
| [`docs/详细设计说明书.md`](docs/详细设计说明书.md) | 函数级设计、5 个核心算法伪代码、前端页面映射 |
| [`docs/数据库设计文档.md`](docs/数据库设计文档.md) | E-R 文字说明、22 张表结构、建表 SQL、数据字典 |
| [`docs/页面规划说明书.md`](docs/页面规划说明书.md) | 24 个页面的布局、组件字段、交互、权限与演示路径 |
| [`docs/api.md`](docs/api.md) | 100 个接口的请求参数、响应结构与错误码 |
| [`docs/error_spec.md`](docs/error_spec.md) | 异常分类、统一错误码、分层处理、幂等设计 |
| [`docs/config.md`](docs/config.md) | 配置项、读取优先级、阈值默认值、密钥管理、禁止硬编码清单 |
| [`docs/部署说明-docker.md`](docs/部署说明-docker.md) | Docker Compose 部署 Flask+MySQL：步骤、环境变量覆盖机制、安全提示 |
| [`docs/部署说明.md`](docs/部署说明.md) | 零基础部署步骤、21 条常见报错排查、封闭环境迁移 |
| [`docs/test.md`](docs/test.md) | 测试方案：15 张用例表、121 个用例、覆盖矩阵 |
| [`docs/答辩讲稿.md`](docs/答辩讲稿.md) | 答辩讲稿与六步演示路径 |
| [`docs/代码评审规范.md`](docs/代码评审规范.md) | 代码评审机制总纲（时机、角色、缺陷分级、通过标准） |
| [`docs/移动端设计说明.md`](docs/移动端设计说明.md) | UniApp Web 镜像版移动端设计（26 页面、菜单角色对齐、路线 A 深度功能） |
| [`docs/桌面与安卓应用打包说明.md`](docs/桌面与安卓应用打包说明.md) | Windows 桌面端 exe 与安卓 UniApp Web 镜像版移动端 APK：使用说明、重新构建方法、验证记录与限制 |
| [`review/README.md`](review/README.md) | 评审规范目录索引与按需加载指南（L1～L4 分颗粒度） |
| [`security-scan-report.md`](security-scan-report.md) | 安全扫描报告：SAST / SCA / 密钥扫描 / 提示词注入四项静态结果 |
| [`skills/SKILL.md`](skills/SKILL.md) | 自编 skill：文档同步校验开发指引（9 步可执行流程） |

---

## 5. 前置部署说明

完整步骤见 [`docs/部署说明.md`](docs/部署说明.md)，此处给出前置条件与快速开始。

### 5.1 环境要求

- Python：受支持的稳定版本（安装时勾选 Add Python to PATH）
- MySQL：社区版或本地已有实例，需创建一个演示库（默认 `cold_chain_demo`）
- 浏览器：支持现代浏览器即可，无需安装客户端

### 5.2 快速开始

```bash
# 1. 进入后端工作目录
cd cold_chain

# 2. 复制配置模板（Windows 可在资源管理器中复制并重命名）
cp config/config.ini.example config/config.ini

# 3. 编辑 config/config.ini，填写数据库连接与密钥
#    密码可通过环境变量 DB_PASSWORD 提供；敏感项不得留空或提交入库

# 4. 一键初始化：建 venv → 精确版本装依赖 → 初始化数据库 → 启动 Flask
python init_env.py

# 5. 按需运行仿真脚本（独立进程，不驻留）
python simulator/simulate_env.py
```

服务启动后访问 `http://127.0.0.1:5000`（地址端口以配置为准）。预设账号由 `init_env.py` 写入，含管理员、仓库操作员、质检员各一个。

### 5.3 安全与复现约定

- `config/config.ini` 仅存在于本地，由 `.gitignore` 排除；仓库只提交 `config.ini.example`
- 数据库密码与 token 签名密钥通过环境变量或本地配置注入，不写入模板、文档与版本库
- `db/schema.sql` 采用删表重建方式，**执行前确认连接的是演示库**
- 仿真固定种子 `seed=20261201`，同一配置下生成数据可复现

### 5.4 桌面端与安卓端应用（可直接打开页面）

仓库提供两个可直接运行的客户端产物，详细说明与重新构建方式见 [`docs/桌面与安卓应用打包说明.md`](docs/桌面与安卓应用打包说明.md)：

| 平台 | 产物 | 使用方式 |
| --- | --- | --- |
| Windows 电脑端 | `release/windows/ColdTrace.exe`（约 31 MB） | 双击即用、无配置向导：pywebview 内嵌独立窗体（无浏览器地址栏）+ 桌面快捷方式 + 单实例；启动器自动拉起本机 MySQL 私有演示实例并建库建表（`cold_chain_demo`，22 张表），随后直接打开 Web 登录页 `http://127.0.0.1:5000/login`（账号登录 / 手机号验证码登录 / 忘记密码 / 企业注册 / 员工邀请码注册 / 游客预览）；演示账号 `admin / admin`、`operator01 / operator01`、`inspector01 / inspector01` |
| 安卓端 | `release/android/ColdTrace.apk`（约 5.1MB） | **UniApp Web 镜像版移动端**（登录页 1:1 复刻 Web、服务地址内置无需填写、26 页面与 Web 一一对应（字段与操作对齐 Web 并保留质检扫码/离线/照片增强）、菜单按 Web data-roles 分角色显隐（管理员 18 / 操作员 12 / 质检员 12 / 企业管理员与企业负责人 19），权限由后端统一管控、同一账号两端可访问功能一致）：启动直接进入与 Web 一致的登录页（账号密码 / 手机号验证码登录 / 忘记密码 + 企业注册 / 员工邀请码注册 / 游客预览入口，无服务器地址输入框与移动端提示文字）；全角色可登录，主打质检员现场作业并支持全部角色完整操作；企业负责人首次登录须改账号名与密码；个人中心展示企业信息并支持手机号绑定；服务地址内置于 `android-app/capacitor.config.json` 的 `appServerUrl`（当前真机部署为 `http://192.168.118.150:5000`，配套后端 `config.ini` `[server] host=0.0.0.0`、手机与电脑同一 WiFi；更换网络/电脑 IP 后改 `appServerUrl` 重新打包）；历史精简版与全量对齐版备份于 `android-app/history/` |

重新构建命令：

```bash
# Windows 桌面端（依赖 desktop/requirements-build.txt 中的 pyinstaller==6.16.0 与 requirements.txt 中的 cryptography==43.0.3）
cold_chain/venv/Scripts/python.exe desktop/build_windows.py
release/windows/ColdTrace.exe --self-test
release/windows/ColdTrace.exe --auto-test

# 安卓端（需 Node 20+ / JDK17 / Android SDK 34；先完成 android-app 与 android-app/uniapp-build 的 npm install）
python android-app/tools/build_web.py                       # 同步 uniapp/ → 编译 UniApp H5 → android-app/www
cd android-app && NODE_OPTIONS="" npx cap sync android
cd android && ./gradlew assembleDebug
```

---

## 6. 当前状态与待办

| 项目 | 状态 |
| --- | --- |
| RePPIT 文档（research / proposal / plan / test） | 已完成 |
| 软件工程正式报告与配套规范文档 | 已完成 |
| 数据库建表 SQL（22 张表，含设备台账、FR-18 字典/配置表、FR-19 网关访问日志表、FR-21 质检照片表、FR-22 维保工单表、FR-23 企业/邀请码表与 FR-24 模拟验证码表） | 已完成 |
| 后端分层骨架与核心业务规则 | 已完成 |
| 温湿度仿真脚本 | 已完成 |
| Web 前端页面（Bootstrap + ECharts） | 已完成（含批次生命周期看板 P12、通用表格增强工具：本地排序/搜索/CSV 导出） |
| 自动化 pytest 用例 | 已完成（1119 项，含 50 接口集成测试 72 项、统计报表 19 项、审计分析 22 项、通知增强 23 项、字典配置 23 项、API 网关 23 项、属性测试 9 项、溯源报告 12 项、指标埋点 11 项、结构化日志 11 项、数据迁移 10 项、部署配置 10 项、扫码批次查询 9 项、质检照片上传 15 项、维保工单 34 项、企业多租户/邀请码/个人中心 52 项、手机号验证码/首次登录强制修改 45 项、批次流转流水线 23 项、企业成员邀请与角色权限 80 项、邀请注册自动账号编码 13 项、车牌号绑定与温湿度区间筛选 21 项、车辆温湿度调节申请 23 项），方案见 [`docs/test.md`](docs/test.md) |
| 前端工具单测 | 已完成（67 例，`npm run test:web`，Node 内置 node:test，无额外依赖）：表格增强 10 + 扫码解析 11 + 离线队列状态机 17 + 离线存储调度 14 + 质检照片 5 + 菜单角色映射与过滤 5 + 请求健壮性内部校验 5 |
| 接口性能压测脚本 | 已完成（`loadtest/locustfile.py`，Locust，真实 Flask+MySQL，只读为主、告警确认默认关闭；脚本与说明见 `loadtest/README.md`） |

> 测试方案（含滞环告警、权限校验、批次溯源、质检备注、批次看板、50 接口集成等多类用例）已完整设计，参见 [`docs/test.md`](docs/test.md)；自动化用例已落地于 `cold_chain/tests/`，其中 `test_api_integration.py` 覆盖全部 50 个接口的异常/边界/权限场景。

---

## 7. 代码规范

- 分层清晰：表现层 → 应用层 → 业务规则层 → 数据访问层 → 数据层，不跨层调用
- 命名统一：变量与函数 `snake_case`，类名 `PascalCase`，常量大写 `SNAKE_CASE`
- 代码添加中文详细注释，便于答辩讲解与代理维护
- 同一业务逻辑仅保留一种实现，由业务规则层统一提供
- 静态校验工具配置见 `pyproject.toml`（ruff / black / isort）；运行 `python check_all.py` 一键汇总全部六项门禁（默认全跑，亦支持 `--only`/`--skip`/`--list`）
- 测试覆盖率用 `python coverage_report.py` 生成（`coverage.xml`、`htmlcov/index.html`），统计范围见 `pyproject.toml` 的 `[tool.coverage.*]`；`--fail-under 80` 可作答辩质量门槛
- 全链路 E2E 用 `npm run e2e` 运行（自动先渲染模板再执行 Playwright 用例），采用 mock 后端不启动 Flask、不连 MySQL；首次需 `npx playwright install chromium` 下载内核
- 前端工具单测用 `npm run test:web` 运行（Node 内置 `node:test`，无需额外依赖），验证 `table-enhance.js` 的 CSV 转义/排序/过滤/导出纯函数、`scan.js` 的扫码解析、`offline-queue.js`/`offline-store.js` 的离线队列状态机与补传调度、`photo.js` 的照片表单构造与 URL 拼装、`menu.js` 的全量菜单与 Web 对齐映射、`request-guard.js` 的请求参数校验/4xx5xx 分流/响应非空字段判断/超时熔断
- 接口性能压测用 `locust -f loadtest/locustfile.py --host http://127.0.0.1:5000` 运行（依赖 `loadtest/requirements-loadtest.txt`），目标为真实 Flask+MySQL；压测前须调大 `config.ini` 的 `login_max_attempts`，告警确认写操作默认关闭
- 接口、字段或业务规则变更时，必须同步更新对应 Markdown 文档

---

## 8. 范围边界

当前版本 Web 管理端（13 项必做功能 + FR-14 冷链设备台账商业化增值模块 + FR-15 统计报表中心授权增值模块 + FR-16 操作日志审计分析授权增值模块 + FR-17 站内通知中心增强授权增值模块 + FR-18 数据字典与参数配置授权增值模块 + FR-19 API 网关层授权增值模块 + Web 功能深化（通用表格增强工具）+ 接口性能压测支撑（Locust）+ 属性测试（hypothesis）+ 全链路溯源报告 PDF（路线 C）+ Prometheus 指标埋点（路线 B-1）+ 结构化日志（路线 B-2）+ Alembic 数据迁移（路线 B-3）+ Docker Compose 部署配置（路线 B-4）+ 校准提醒与设备维保工单（FR-22 授权增值模块）+ 个人中心企业展示/手机号验证码登录/负责人首次登录强制修改（FR-24 授权增值模块））已完整实现并可演示；UniApp Web 镜像版移动端已完整交付源码与安卓 APK（`release/android/ColdTrace.apk`）。不开放温湿度原始数据人工录入入口，不引入复杂控制算法。阈值判定按【批次覆盖 → 品类模板 → 档案兜底】三级优先级解析（FR-13，已授权新增）。FR-14 设备台账面向付费场景设计、解决生鲜冷链真实痛点，为已授权新增模块，不编造商业化落地案例。所有业务动作由人工最终确认，代码变更须人工审核后再上传。
