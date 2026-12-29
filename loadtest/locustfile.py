"""Locust 压测脚本：冷链两段溯源监测系统 Web 接口性能压测（FR-20 压测支撑）。

设计约束（严格遵守）：
1. 本脚本独立放在 loadtest/ 目录，不修改任何业务代码、数据表与现有 100 个接口；
2. 压测目标为真实本地 Flask 服务 + MySQL（host 由命令行 --host 或环境变量指定）；
3. 场景以只读查询为主，告警确认为唯一写操作且默认低权重、可通过环境变量关闭，
   避免大量写操作污染业务数据；登录仅在用户启动时执行一次（on_start）；
4. 账号、密码、基础地址全部从环境变量读取，默认取 init_env 的预置演示账号，
   不硬编码任何私有信息；
5. 登录接口有来源 IP 固定窗口限流（默认 10 次/60s），压测前须把 config.ini 的
   login_max_attempts 调大至大于并发用户数，否则登录会被 1006 限流、token 获取失败。

运行方式（详见 loadtest/README.md）：
    locust -f loadtest/locustfile.py --host http://127.0.0.1:5000
    locust -f loadtest/locustfile.py --host http://127.0.0.1:5000 --headless \
        -u 20 -r 5 -t 60s --html loadtest/report.html
"""

import os
import time

from locust import HttpUser, between, task

# 压测账号：默认取 init_env 预置操作员（具备只读 + 告警确认权限）
LOCUST_USERNAME = os.getenv("LOCUST_USERNAME", "operator01")
LOCUST_PASSWORD = os.getenv("LOCUST_PASSWORD", "operator01")

# 是否启用告警确认写操作：默认关闭，避免污染业务数据；
# 需要在测试库评估写路径性能时显式设为 true
ENABLE_ALARM_CONFIRM = os.getenv("LOCUST_ENABLE_ALARM_CONFIRM", "false").lower() in (
    "1",
    "true",
    "yes",
)

# 登录重试：首次登录若被限流（1006），等待后重试，最多重试次数与间隔可配置
LOGIN_RETRIES = int(os.getenv("LOCUST_LOGIN_RETRIES", "3"))
LOGIN_RETRY_WAIT = float(os.getenv("LOCUST_LOGIN_RETRY_WAIT", "2"))


class ColdChainReadOnlyUser(HttpUser):
    """模拟只读为主的真实用户：登录后反复查询看板、告警、温湿度与溯源。

    wait_time 控制每个虚拟用户两次任务之间的思考时间（1~3 秒），
    更贴近真实操作节奏，也降低对单实例 Flask 的瞬时冲击。
    """

    # 未通过 --host 指定时使用的默认地址（命令行 --host 优先）
    host = os.getenv("LOCUST_BASE_URL", "http://127.0.0.1:5000")
    wait_time = between(1, 3)

    def on_start(self):
        """每个虚拟用户启动时登录一次，注入 Bearer token 到会话请求头。"""
        token = self._login_with_retry()
        if token:
            # Locust 的 client 是 requests.Session，headers 更新后全局生效
            self.client.headers.update({"Authorization": "Bearer " + token})
        else:
            # 登录失败不抛异常（避免压测整体终止），后续请求会返回 401，
            # 报告中的失败率会升高，压测人员据 README 排查限流或账号问题。
            self.environment.events.request.fire(
                request_type="POST",
                name="/api/auth/login",
                response_time=0,
                response_length=0,
                exception=RuntimeError("登录失败：请检查账号或登录限流配置"),
            )

    def _login_with_retry(self):
        """登录并对 1006 限流做有限重试，返回 token 或 None。"""
        for attempt in range(LOGIN_RETRIES + 1):
            response = self.client.post(
                "/api/auth/login",
                json={"username": LOCUST_USERNAME, "password": LOCUST_PASSWORD},
                name="/api/auth/login",
            )
            if response.status_code == 200:
                body = response.json()
                if body.get("code") == 0:
                    return body.get("data", {}).get("token")
                if body.get("code") == 1006 and attempt < LOGIN_RETRIES:
                    # 登录触发限流：等待后重试，避免大量并发登录瞬间打满窗口
                    time.sleep(LOGIN_RETRY_WAIT)
                    continue
            if attempt < LOGIN_RETRIES:
                time.sleep(LOGIN_RETRY_WAIT)
        return None

    @task(5)
    def board_summary(self):
        """看板状态分布统计（只读，三角色）：最高频的概览查询。"""
        self.client.get("/api/batches/board/summary", name="/api/batches/board/summary")

    @task(5)
    def board_list(self):
        """看板批次筛选分页（只读，三角色）：带状态与分页参数。"""
        self.client.get(
            "/api/batches/board/list",
            params={"status": "in_storage", "page": 1, "page_size": 20},
            name="/api/batches/board/list",
        )

    @task(4)
    def alarm_list(self):
        """告警列表（只读，三角色）：按未处理状态筛选。"""
        self.client.get(
            "/api/alarms",
            params={"status": "pending", "page": 1, "page_size": 20},
            name="/api/alarms",
        )

    @task(3)
    def env_data(self):
        """温湿度历史查询（只读，三角色）：按批次编号分页。"""
        self.client.get(
            "/api/env-data",
            params={"batch_no": "B20260001", "page": 1, "page_size": 20},
            name="/api/env-data",
        )

    @task(3)
    def statistics_overview(self):
        """经营概览统计（只读，三角色）：聚合查询，验证统计接口性能。"""
        self.client.get("/api/statistics/overview", name="/api/statistics/overview")

    @task(2)
    def equipment_list(self):
        """设备台账列表（只读，三角色）：分页查询。"""
        self.client.get(
            "/api/equipment",
            params={"page": 1, "page_size": 20},
            name="/api/equipment",
        )

    @task(2)
    def notification_unread(self):
        """未读通知计数（只读，三角色）：高频轻量查询。"""
        self.client.get(
            "/api/notifications/unread-count", name="/api/notifications/unread-count"
        )

    @task(1)
    def trace_batch(self):
        """批次溯源（只读，三角色）：五类数据聚合，相对重量级查询。"""
        self.client.get("/api/trace/B20260001", name="/api/trace/<batch_no>")

    @task(1)
    def confirm_alarm(self):
        """告警确认（唯一写操作）：默认不执行，需显式开启。

        流程：先查未处理告警取 id，再确认。重复确认返回 4004（原子更新
        0 行），不会重复污染数据。仅在测试库且设置
        LOCUST_ENABLE_ALARM_CONFIRM=true 时启用，避免污染业务数据。
        """
        if not ENABLE_ALARM_CONFIRM:
            return
        response = self.client.get(
            "/api/alarms",
            params={"status": "pending", "page": 1, "page_size": 20},
            name="/api/alarms[pending-for-confirm]",
        )
        if response.status_code != 200:
            return
        items = response.json().get("data", {}).get("list", [])
        if not items:
            return
        alarm_id = items[0].get("id")
        self.client.post(
            "/api/alarms/%s/confirm" % alarm_id,
            json={"remark": "locust-loadtest"},
            name="/api/alarms/<id>/confirm",
        )
