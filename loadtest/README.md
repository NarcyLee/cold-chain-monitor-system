# Locust 压测脚本说明（FR-20 压测支撑）

本目录提供冷链两段溯源监测系统的接口性能压测脚本，**只新增脚本与依赖配置，不修改任何业务代码、数据表与现有 100 个接口**。压测目标为**真实本地 Flask 服务 + MySQL**，与功能测试（monkeypatch 隔离数据库）互补。

## 一、文件清单

| 文件 | 说明 |
| --- | --- |
| `locustfile.py` | Locust 用户行为定义：登录 + 只读查询为主 + 告警确认为可控写操作 |
| `requirements-loadtest.txt` | 压测依赖精确版本（locust==2.32.10） |
| `README.md` | 本文档：运行方式、场景、结果说明与污染控制 |

## 二、运行前提

1. **数据库与服务**：按 `docs/部署说明.md` 初始化 MySQL 并执行 `python init_env.py --init-db`，再 `python app.py` 启动 Flask 服务（默认 `http://127.0.0.1:5000`）。压测会真实查询 MySQL。
2. **安装压测依赖**：`pip install -r loadtest/requirements-loadtest.txt`（建议装入 `cold_chain/venv`）。
3. **调大登录限流**（关键）：登录接口默认单 IP 限流 10 次/60s。压测时每个虚拟用户启动都会登录一次，并发用户数超过阈值会触发 1006，导致 token 获取失败。请把 `cold_chain/config/config.ini` 的 `[security] login_max_attempts` 调大到**大于并发用户数**（如 1000），`login_window_seconds` 保持 60。
4. **使用测试库**：务必在测试环境的数据库上压测，不要指向生产库；告警确认写操作默认关闭。

## 三、运行方式

在仓库根目录执行：

```bash
# 交互式：打开 http://localhost:8089 配置并发用户数与启动
locust -f loadtest/locustfile.py --host http://127.0.0.1:5000

# 命令行无界面：20 用户、每秒增加 5 个、持续 60 秒，生成 HTML 报告
locust -f loadtest/locustfile.py --host http://127.0.0.1:5000 \
  --headless -u 20 -r 5 -t 60s --html loadtest/report.html
```

账号与基础地址可用环境变量覆盖（不硬编码私有信息）：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `LOCUST_USERNAME` | `operator01` | 压测账号（预置操作员） |
| `LOCUST_PASSWORD` | `operator01` | 压测密码 |
| `LOCUST_BASE_URL` | `http://127.0.0.1:5000` | 未指定 `--host` 时的目标地址 |
| `LOCUST_ENABLE_ALARM_CONFIRM` | `false` | 是否启用告警确认写操作 |
| `LOCUST_LOGIN_RETRIES` | `3` | 登录遇 1006 限流的重试次数 |
| `LOCUST_LOGIN_RETRY_WAIT` | `2` | 登录重试间隔（秒） |

## 四、压测场景（以只读为主）

| 场景 | 接口 | 权重 | 类型 | 说明 |
| --- | --- | --- | --- | --- |
| 看板概览 | GET /api/batches/board/summary | 5 | 只读 | 三态分布统计 |
| 看板列表 | GET /api/batches/board/list | 5 | 只读 | 状态 + 分页 |
| 告警列表 | GET /api/alarms | 4 | 只读 | 按未处理状态筛选 |
| 温湿度查询 | GET /api/env-data | 3 | 只读 | 按批次分页 |
| 经营概览 | GET /api/statistics/overview | 3 | 只读 | 聚合统计 |
| 设备台账 | GET /api/equipment | 2 | 只读 | 分页查询 |
| 未读通知 | GET /api/notifications/unread-count | 2 | 只读 | 轻量高频 |
| 批次溯源 | GET /api/trace/\<batch_no\> | 1 | 只读 | 五类数据聚合 |
| 告警确认 | POST /api/alarms/\<id\>/confirm | 1 | 写（可控） | 默认关闭，需显式开启 |

**污染控制**：登录仅在虚拟用户启动时执行一次（`on_start`），不是每次任务都登录；所有写操作中只有告警确认一个，且默认关闭（`LOCUST_ENABLE_ALARM_CONFIRM=false`），开启后也针对已存在的 pending 告警做原子确认（重复确认返回 4004 无副作用），不新建批次、不提交质检、不修改档案。

## 五、压测结果说明

Locust 报告（终端实时 / `--html` 生成 HTML）关键指标：

| 指标 | 含义 | 本地单实例参考目标 |
| --- | --- | --- |
| Type / Name | 请求方法与接口名 | 见上表场景 |
| Requests | 总请求数 | 越高越好 |
| Fails | 失败请求数 | 只读场景应为 0 |
| Median / Average | 响应时间中位数 / 均值 | 只读接口宜 < 500 ms |
| 95% / 99% | 95 / 99 分位响应时间 | 宜 < 1000 ms |
| RPS | 每秒请求数（吞吐量） | 反映系统容量 |

**失败排查顺序**：① 先看登录（`/api/auth/login`）是否因 1006 限流失败 → 调大 `login_max_attempts`；② 再看是否 401 → token 注入失败或账号被禁用；③ 聚合查询（statistics/trace）耗时偏高 → 检查索引与数据量。详细错误码见 `docs/error_spec.md`。

**报告产物**：`report.html`（`--html` 生成，可截图写入答辩材料）、`report_stats.csv` / `report_history.csv`（若加 `--csv`）。报告文件由 `.gitignore` 忽略，不污染仓库。

## 六、约束与边界

- 压测脚本不启动服务、不初始化数据库、不推送代码；这些由人工按部署文档执行。
- 登录限流本身是业务保护机制，压测前调大阈值仅用于本地测试环境，不修改业务代码中的限流逻辑。
- 告警确认写操作默认关闭，开启需人工明确设置环境变量并确认使用测试库。

## 七、项目规约（工程规范）

**加载时机**：修改压测场景、断言或运行说明时加载本节。

- **边界**：本目录独立，不改动业务代码、数据表与现有 100 个接口；仅新增脚本与精确版本依赖（`locust==2.32.10`）。
- **只读优先**：场景以只读查询为主；唯一写操作（告警确认）默认关闭，经环境变量 `LOCUST_ENABLE_ALARM_CONFIRM` 显式开启。
- **运行约束**：不启动长期驻留服务、不自动执行压测；由人工启动本地 Flask+MySQL 后运行；压测前须调大 `config.ini` 的 `login_max_attempts`，避免 1006 限流。
- **评审与安全**：按需加载 `review/code-review.md` L1 与 `review/security-review-checklist.md` S-11；提交前 `python check_all.py` 6/6（1119 项 pytest 零回归）。
