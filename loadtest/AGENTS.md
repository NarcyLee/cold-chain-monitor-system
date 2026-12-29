# loadtest/AGENTS.md
> 总规范请参考项目根目录 `AGENTS.md`，本文件仅补充接口性能压测目录专属约束，根文件规则全部继承生效。

## 1. 目录用途
提供冷链两段溯源监测系统的接口性能压测脚本（FR-20 压测支撑）：只新增脚本与精确版本依赖，**不修改任何业务代码、数据表与现有接口**。压测目标为真实本地 Flask 服务 + MySQL，与功能测试（monkeypatch 隔离数据库）互补。

## 2. 包含文件
| 文件 | 说明 |
| --- | --- |
| `locustfile.py` | Locust 用户行为定义：登录 + 只读查询为主 + 告警确认为可控写操作；账号/密码/地址全部从环境变量读取 |
| `requirements-loadtest.txt` | 压测依赖精确版本（`locust==2.32.10`） |
| `README.md` | 运行方式、场景、结果说明、污染控制与项目规约 |
| `AGENTS.md` | 本文件：压测目录专属规约 |

## 3. 执行方式
```bash
# 前提：按 docs/部署说明.md 初始化 MySQL，启动 Flask（python app.py），
# 安装依赖并调大 config.ini 的 [security] login_max_attempts（> 并发用户数）
pip install -r loadtest/requirements-loadtest.txt

# 交互式：打开 http://localhost:8089 配置并发数与启动
locust -f loadtest/locustfile.py --host http://127.0.0.1:5000

# 无界面：20 用户、每秒增加 5 个、持续 60 秒、生成 HTML 报告
locust -f loadtest/locustfile.py --host http://127.0.0.1:5000 \
  --headless -u 20 -r 5 -t 60s --html loadtest/report.html
```
环境变量覆盖：`LOCUST_USERNAME`（默认 `operator01`）、`LOCUST_PASSWORD`、`LOCUST_BASE_URL`、`LOCUST_ENABLE_ALARM_CONFIRM`（默认 `false`）、`LOCUST_LOGIN_RETRIES`、`LOCUST_LOGIN_RETRY_WAIT`。报告产物 `report.html` / `report_stats.csv` 由 `.gitignore` 忽略，不污染仓库。

## 4. 边界约束
1. **只读优先、污染可控**：场景以只读查询为主（看板、告警、温湿度、统计、设备、通知、溯源）；唯一写操作为告警确认，默认关闭（`LOCUST_ENABLE_ALARM_CONFIRM=false`），开启后也仅对已存在 pending 告警原子确认（重复确认返回 4004 无副作用），不新建批次、不提交质检、不修改档案。
2. **不启动服务、不初始化库、不推送代码**：由人工按部署文档启动本地 Flask+MySQL 后运行；压测前须调大 `config.ini` 的 `login_max_attempts` 避免 1006 限流（仅本地测试环境，不改业务限流逻辑）。
3. **账号非硬编码**：账号、密码、基础地址全部从环境变量读取，默认取 `init_env.py` 预置演示账号。
4. **登录仅启动时执行一次**：`on_start` 登录一次，非每次任务都登录，避免触发限流。
5. **测试库隔离**：务必在测试库压测，不指向生产库；开启写操作须人工明确确认。

## 5. 验收标准
- 只读场景 Fails 为 0；登录不因 1006 限流失败；只读接口中位/均值宜 < 500 ms、95/99 分位宜 < 1000 ms。
- 压测脚本不引入业务代码、数据表与接口变更；`ruff` / `black` / `isort` 通过（纳入门禁检查范围）。
- `python check_all.py` 6/6 PASS；报告产物不入库。

## 6. 当前基线口径（与根目录 `AGENTS.md:76` 一致）
23 业务蓝图、100 接口、22 表、24 Web 页面、1119 项 pytest、67 项前端工具单测、3 项 E2E、覆盖率 89.11%；FR-01～FR-24、BR-01～BR-05。压测不改动上述基线。

## 按需加载
- 改压测场景或运行说明前：`loadtest/README.md`（运行方式、场景表、失败排查顺序）、`review/code-review.md` L1、`review/security-review-checklist.md`；错误码见 `docs/error_spec.md`。
