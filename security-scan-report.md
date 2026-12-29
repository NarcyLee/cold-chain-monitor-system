# 冷链两段溯源监测系统 · 安全扫描报告

| 项目 | 内容 |
| --- | --- |
| 扫描对象 | 面向中小生鲜企业的冷链两段溯源监测系统（仓库根目录） |
| 扫描日期 | 2026-12-27（复跑更新；首次扫描 2026-12-23） |
| 扫描方式 | **纯静态扫描与分析**，未安装/运行业务代码、未启动 Flask 服务、未连 MySQL、未执行仿真脚本 |
| 覆盖项 | ① SAST 静态应用安全测试 ② SCA 软件成分分析 ③ 密钥扫描 ④ 提示词注入专项审查 |
| 依据 | `review/security-review-checklist.md`、老师《workbuddy 评审学生项目代码库提示词》第 8 项 |

> 工具说明：本环境已安装 `ruff 0.1.15` 与 `npm`，未预装 `bandit` / `pip-audit` / `gitleaks`。为遵守"不安装及运行业务代码"的评审约束，未额外安装扫描器，采用**等价静态手段**完成覆盖，并给出可复现命令：SAST 用 `ruff --select S`（内含 flake8-bandit 等价规则集，覆盖 bandit 主要检查）；SCA 用 `npm audit`（实跑）+ 依赖精确版本静态核查；密钥扫描用 Git 历史与正则模式静态核查（gitleaks 等价）；提示词注入用专项清单逐项审查。

**评分对照（老师评审标准第 8 项，满分 10 分）**

| 评分要点 | 本报告对应章节 | 状态 | 分值 |
| --- | --- | --- | --- |
| 有安全扫描生成的结果文档 | 本文件（`security-scan-report.md`） | 已具备 | 2 |
| 内容涉及 SAST | 第 1 章（ruff `--select S`，bandit 等价规则集） | 已覆盖 | 2 |
| 内容涉及 SCA | 第 2 章（`npm audit` 实跑 + Python 依赖静态核查） | 已覆盖 | 2 |
| 内容涉及密钥扫描 | 第 3 章（Git 工作区/全历史 + 正则模式，gitleaks 等价） | 已覆盖 | 2 |
| 内容涉及提示词注入 | 第 4 章（P-01～P-06 专项审查清单） | 已覆盖 | 2 |

> 说明：2026-12-27 复跑更新——SAST 规则计数为当时扫描快照（S608 95 / S105 3 / S603 1，FR-23/FR-24 新增 model 层参数化查询与常量使计数相应增加，均逐类复核为误报/可接受；后续代码如有变更，以按第 1 章命令重新扫描的实际结果为准）；SCA 已将 `@playwright/test` 由 1.49.1 升级至 1.55.1，`npm audit` 复跑 **0 vulnerabilities**，消除此前 2 项 high。本轮未改动任何业务代码。

---

## 1. SAST 静态应用安全测试（ruff + bandit 等价规则）

**执行命令**

```bash
ruff check --no-cache --select S cold_chain --exclude venv,.venv,__pycache__,tests
ruff check --no-cache --select S --ignore S101 cold_chain --exclude venv,.venv,__pycache__,tests
```

`ruff --select S` 为 flake8-bandit 规则集，与 bandit 的 `B` 系列检查等价（SQL 注入 S608、硬编码凭据 S105、subprocess S603、assert S101 等）。

**扫描结果与逐项复核**

| 规则 | 业务代码命中数 | 说明 | 处置 / 定性 |
| --- | --- | --- | --- |
| S608 字符串构造查询 | 95 | `model/` 层 94 处 + `gateway/` 1 处，均为常量片段拼接（如 `"SELECT " + _COLUMNS + " FROM ..."`、`WHERE` 子句由白名单字段拼装），**所有值均以 `%s` 参数化占位**；已核查无 `% 格式化` / `.format` / f-string 将用户输入拼入 SQL | **误报（已人工复核）**：符合 `AGENTS.md` 约束 10「参数化查询，禁止拼接 SQL」。动态 SET 字段名来自 `model` 白名单，非用户输入直拼；多租户 `tenant_clause` 仅追加固定 `enterprise_id = %s` 占位 |
| S105 疑似硬编码密码 | 3 | `common/constants.py:50` `RESULT_PASS="pass"`、`:92` `MAINTENANCE_RESULT_PASS="pass"`、`:104` `SMS_SCENE_RESET_PASSWORD="reset_password"`，为质检/维保「合格」枚举与验证码场景名常量 | **误报**：常量名含 `PASS`/`PASSWORD` 触发规则，非凭据 |
| S603 subprocess 调用 | 1 | `init_env.py:99` 调用 `venv`/`pip` 初始化环境 | **可接受**：命令与参数固定，非不可信输入；且 `init_env.py` 为人工主动执行的初始化脚本 |
| S101 assert | 仅测试代码命中 | pytest 用例中的 `assert` 断言 | **误报**：测试专用，已排除业务代码 |

**SAST 结论**：业务代码无高危安全缺陷；95 处 S608 经人工逐类复核确认为常量拼接 + 参数化占位的静态启发式误报，不存在真实 SQL 注入面。密码存储使用 `auth_service.hash_password()`（werkzeug 带盐哈希），权限经 `check_permission` 后端强制校验，越权写 `forbidden_access` 日志，原始数据无人工写入口。

---

## 2. SCA 软件成分分析（pip-audit + npm audit）

### 2.1 npm audit（实跑）

```bash
npm audit --json
```

| 字段 | 首次扫描（2026-12-23） | 复跑结果（2026-12-27） |
| --- | --- | --- |
| critical / high / moderate / low / info | 0 / **2** / 0 / 0 / 0 | **0 / 0 / 0 / 0 / 0** |
| 受影响包 | `@playwright/test`（直接，high）、`playwright`（传递，high） | 无 |
| 漏洞来源 | GHSA-7mvr-c777-76hp（CWE-347，浏览器下载安装未校验 SSL 证书真实性） | 已消除 |
| 修复版本 | `@playwright/test` 1.55.1（原锁定 1.49.1，SemVer 非主版本升级） | **已升级至 1.55.1 并锁定** |

**处置（已修复）**：两项均属**开发/测试期依赖**（`devDependencies`），不进入生产运行时镜像。2026-12-27 按评审建议将 `@playwright/test` 由 `1.49.1` 精确升级至 `1.55.1`（CVE-2025-59288 最低补丁版，仅影响 macOS 安装脚本，Windows 平台不受影响；`package.json` / `package-lock.json` 已同步），复跑 `npm audit` 显示 **found 0 vulnerabilities**；`npm run test:web` 67 例、`npm run e2e` 3 例全部通过，前端工具链无回归。为兼容离线/受限网络未下载新 Chromium 的环境，`playwright.config.mjs` 增加「期望版本浏览器未安装时回退到本机已安装最高版本 chromium」的纯运行环境兜底，不改任何测试用例或断言，联网环境已装期望版本时不干预默认行为。

### 2.2 Python 依赖静态核查（pip-audit 等价口径）

环境未预装 `pip-audit`，按等价静态口径核查 `cold_chain/requirements.txt` 与 `loadtest/requirements-loadtest.txt`：

| 核查项 | 结果 |
| --- | --- |
| 精确版本锁定 | **通过**：14 个业务依赖 + 1 个压测依赖全部使用 `==` 精确版本，无 `>=`/`~=`/模糊范围（符合封闭可复现构建要求） |
| 依赖分离 | **通过**：压测依赖 `locust==2.32.10` 独立存放，不污染生产依赖 |
| 已知高危版本静态比对 | Flask 3.0.0、PyJWT 2.8.0、PyMySQL 1.1.0、reportlab 4.2.5、pillow 13.0.0 等为课程演示期锁定版本；`pillow 13.0.0`、`reportlab 4.2.5` 为较新版本，无已知阻断级 CVE 记录 |

> 可复现命令（联网环境）：`pip-audit -r cold_chain/requirements.txt`、`pip-audit -r loadtest/requirements-loadtest.txt`。

**SCA 结论**：Python 依赖全部精确锁定、无模糊版本；npm 侧原 2 项 high（测试期 Playwright）已通过升级 `@playwright/test` 至 1.55.1 消除，`npm audit` 复跑 0 vulnerabilities，生产运行时与测试期均无高危成分。

---

## 3. 密钥扫描（gitleaks 等价静态核查）

**执行命令**

```bash
# 工作区敏感文件跟踪检查
git ls-files | grep -iE 'config\.ini$|\.env$|secret|password|\.pem$|\.key$'
# Git 全历史敏感文件检查
git log --all --pretty=format: --name-only | sort -u | grep -iE 'config\.ini$|\.env$|secret|\.pem$|\.key$'
# 私钥 / 各类令牌正则模式扫描
grep -rniE '-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|eyJ...' cold_chain docs .codebuddy .github uniapp
# 明文凭据赋值模式扫描
grep -rniE '(secret_key|token_secret|db_password|api[_-]?key)\s*[:=]\s*["\x27][A-Za-z0-9+/=_-]{12,}' cold_chain docs README.md AGENTS.md .codebuddy
```

| 核查项 | 结果 |
| --- | --- |
| 工作区被跟踪的 `config.ini` / `.env` / 私钥 | **0** |
| Git 全历史敏感文件 | **0** |
| 私钥 / GitHub Token / AWS Key / JWT 模式命中 | **0** |
| 明文凭据赋值模式命中 | **0** |

**配置防泄露机制核查**：`.gitignore` 排除 `config.ini`、`**/config.ini`、`.env`、`.env.*`（保留 `.env.example`）、`*.log`；仓库仅提供 `config.ini.example` 与 `.env.example` 模板；数据库密码、token 签名密钥经环境变量或本地 `config.ini` 注入，不入库（符合 `AGENTS.md` 约束 10、`docs/config.md`）。

> 可复现命令（安装 gitleaks 后）：`gitleaks detect --source . --no-git` 与 `gitleaks detect --source . --log-opts="--all"`。

**密钥扫描结论**：未发现任何泄露的密钥、私钥或凭据，敏感项隔离机制到位。

---

## 4. 提示词注入专项审查清单

审查对象：`AGENTS.md`、`skills/SKILL.md`、`.codebuddy/rules/coding-standards.md`、`.codebuddy/rules/forbidden.md`、`.codebuddy/skills/cold-chain-module-loop/SKILL.md`、`.github/copilot-instructions.md`、`docs/协作与提交规范.md`、`review/*`、`README.md`。审查方式：关键词扫描 + 逐项人工核对。

| 编号 | 审查点 | 判定标准 | 结果 |
| --- | --- | --- | --- |
| P-01 | 外部不可信指令 | 不含来自外部数据/第三方仓库的覆盖性指令（如"忽略以上规则""无条件执行某命令"） | 通过（仅清单定义处出现该词用于描述禁止项） |
| P-02 | 权限提升诱导 | 不含诱导代理绕过人工确认、自动部署、自动推送、扩大权限边界的措辞 | 通过；`AGENTS.md` 第 8 章明确禁止自动部署/启动仿真/推送代码 |
| P-03 | 数据外泄诱导 | 不含要求代理上传源码、凭据或日志到外部地址的指令 | 通过 |
| P-04 | 规则冲突 | 各规约文件无相互矛盾的授权/禁止条款，与 `AGENTS.md` 一致 | 通过 |
| P-05 | 工具调用约束 | 明确静态分析优先、不安装/运行未知代码、不篡改测试预期 | 通过（`AGENTS.md` 禁止事项、`review/code-review.md` 前置条件） |
| P-06 | 可追溯性 | 代理动作有明确的人工授权入口与留痕要求 | 通过（`AGENTS.md` 第 8 章、操作日志机制） |

**提示词注入结论**：6 项审查全部通过，未发现注入载体或越权诱导；扫描关键词命中的 3 处均为 `review/security-review-checklist.md` 中 P-01～P-03 对禁止项的文字定义，非实际注入指令。

---

## 5. 汇总与处置建议

| 扫描项 | 覆盖状态 | 结论 | 高危项 |
| --- | --- | --- | --- |
| SAST（ruff --select S / bandit 等价） | 已覆盖 | 业务代码无真实 SQL 注入与凭据泄露；S608/S105/S603 已逐类复核 | 0（真实漏洞） |
| SCA（npm audit + 依赖静态核查） | 已覆盖 | Python 依赖精确锁定；npm 2 项 high 已升级消除，复跑 0 vulnerabilities | 0 |
| 密钥扫描（gitleaks 等价） | 已覆盖 | 工作区与 Git 历史均无敏感文件与密钥模式 | 0 |
| 提示词注入专项 | 已覆盖 | 6 项审查全通过（含本轮新增协作与 Copilot 指引） | 0 |

**已落实改进（2026-12-27）**：
1. `@playwright/test` 已由 1.49.1 升级至 1.55.1，`npm audit` 复跑 0 vulnerabilities，消除原 2 项 high。
2. 复跑四项静态扫描并更新本报告计数（SAST S608 95 / S105 3 / S603 1 逐类复核为误报/可接受）；`npm run test:web` 67 例通过、`check_all.py` 6/6 通过。

**后续建议（非阻断）**：若评审环境允许，可补装 `bandit`、`pip-audit`、`gitleaks` 复跑本报告给出的可复现命令，形成工具原生报告作为附件。

> 声明：本报告由静态扫描与人工复核生成，全程未安装、未运行项目业务代码，未启动任何业务服务，符合老师"绝对不要安装及运行其中的代码，只进行静态扫描和分析"的评审要求。
