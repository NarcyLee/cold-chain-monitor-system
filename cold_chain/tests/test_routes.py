"""路由层自动化测试：用 Flask test_client 覆盖各 /api 接口的参数解析与响应。

权限校验与 service 调用全部 monkeypatch，不连数据库、不签发真实 JWT。
"""

import pytest
from flask import Flask

from route import (
    account_bp,
    archive_bp,
    auth_bp,
    batch_bp,
    log_bp,
    monitor_bp,
    quality_bp,
    threshold_bp,
    transport_bp,
)


@pytest.fixture
def client(monkeypatch):
    """构造仅注册 API 蓝图的轻量应用，并替换权限校验。"""
    app = Flask(__name__)
    for blueprint in (
        auth_bp.auth_bp,
        account_bp.account_bp,
        archive_bp.archive_bp,
        batch_bp.batch_bp,
        monitor_bp.monitor_bp,
        quality_bp.quality_bp,
        log_bp.log_bp,
        transport_bp.transport_bp,
        threshold_bp.threshold_bp,
    ):
        app.register_blueprint(blueprint)

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "admin", "role": "admin"},
    )
    return app.test_client()


def test_login_route(client, monkeypatch):
    """登录路由：mock service 返回 token。"""
    monkeypatch.setattr(
        "service.auth_service.login",
        lambda username, password, ip: {"token": "T", "user": {"username": username}},
    )
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "p"})
    assert resp.status_code == 200
    assert resp.get_json()["data"]["token"] == "T"


def test_logout_route(client, monkeypatch):
    """登出路由调用 service.logout；须携带 token。"""
    monkeypatch.setattr("service.auth_service.logout", lambda token: None)
    resp = client.post("/api/auth/logout", headers={"Authorization": "Bearer T"})
    assert resp.get_json()["code"] == 0


def test_list_accounts_route(client, monkeypatch):
    """账号列表：分页参数传给 service，响应含 list/total。"""
    seen = {}

    def fake_list(filters, page, page_size):
        seen.update({"page": page, "page_size": page_size})
        return [{"id": 1, "username": "admin"}]

    monkeypatch.setattr("service.user_service.list_users", fake_list)
    monkeypatch.setattr("service.user_service.list_users_total", lambda filters: 7)
    resp = client.get("/api/accounts?page=2&page_size=5")
    body = resp.get_json()
    assert body["data"]["list"] == [{"id": 1, "username": "admin"}]
    assert body["data"]["total"] == 7
    assert seen == {"page": 2, "page_size": 5}


def test_create_account_route(client, monkeypatch):
    """新增账号：请求体转发给 service。"""
    seen = {}

    def fake_create(data, operator):
        seen.update({"data": data, "operator": operator})
        return {"id": 2, "username": data["username"]}

    monkeypatch.setattr("service.user_service.create_user", fake_create)
    resp = client.post(
        "/api/accounts",
        json={"username": "op", "password": "pass12345", "role": "operator"},
    )
    assert resp.get_json()["data"]["username"] == "op"
    assert seen["operator"] == "admin"


def test_list_batches_route(client, monkeypatch):
    """批次列表：返回分页结构。"""
    monkeypatch.setattr(
        "service.batch_service.list_batches",
        lambda filters, page, page_size: [{"id": 1}],
    )
    monkeypatch.setattr("service.batch_service.list_batches_total", lambda filters: 1)
    resp = client.get("/api/batches")
    assert resp.get_json()["data"]["total"] == 1


def test_create_batch_route(client, monkeypatch):
    """新建批次：请求体与当前操作员转发。"""
    seen = {}

    def fake_create(data, operator):
        seen.update({"data": data, "operator": operator})
        return data

    monkeypatch.setattr("service.batch_service.create_batch", fake_create)
    resp = client.post("/api/batches", json={"batch_no": "B1", "product_name": "苹果"})
    assert resp.get_json()["data"]["batch_no"] == "B1"
    assert seen["operator"] == "admin"


def test_trace_route(client, monkeypatch):
    """溯源路由：批次编号作为路径参数传给聚合服务。"""
    seen = {}

    def fake_trace(batch_no):
        seen["batch_no"] = batch_no
        return {"batch": {"batch_no": batch_no}, "alarms": []}

    monkeypatch.setattr("service.trace_service.trace_batch", fake_trace)
    resp = client.get("/api/trace/B20260001")
    assert resp.get_json()["data"]["batch"]["batch_no"] == "B20260001"
    assert seen["batch_no"] == "B20260001"


def test_env_data_route(client, monkeypatch):
    """温湿度查询：批次与时间段作为查询参数转发。"""
    seen = {}

    def fake_query(batch_no, start, end, page, page_size):
        seen.update({"batch_no": batch_no, "start": start, "end": end})
        return {"list": [{"id": 1}], "total": 1, "page": page, "page_size": page_size}

    monkeypatch.setattr("service.env_service.query_env_data", fake_query)
    resp = client.get(
        "/api/env-data?batch_no=B1&start_time=2026-12-01T00:00:00"
        "&end_time=2026-12-02T00:00:00"
    )
    assert resp.get_json()["data"]["total"] == 1
    assert seen["batch_no"] == "B1"


def test_dashboard_route(client, monkeypatch):
    """实时看板：批次编号转发。"""
    monkeypatch.setattr(
        "service.env_service.dashboard_realtime",
        lambda batch_no: {"batch_no": batch_no, "series": []},
    )
    resp = client.get("/api/dashboard/realtime?batch_no=B1")
    assert resp.get_json()["data"]["series"] == []


def test_list_alarms_route(client, monkeypatch):
    """告警列表：筛选条件转发，响应含 total。"""
    monkeypatch.setattr(
        "service.monitor_service.list_alarms", lambda filters, page, page_size: []
    )
    monkeypatch.setattr("service.monitor_service.list_alarms_total", lambda filters: 0)
    resp = client.get("/api/alarms?status=pending")
    assert resp.get_json()["data"]["total"] == 0


def test_confirm_alarm_route(client, monkeypatch):
    """确认告警：告警编号与备注转发。"""
    seen = {}

    def fake_confirm(alarm_id, operator, remark):
        seen.update({"alarm_id": alarm_id, "operator": operator, "remark": remark})
        return {"id": alarm_id, "status": "confirmed"}

    monkeypatch.setattr("service.monitor_service.confirm_alarm", fake_confirm)
    resp = client.post("/api/alarms/5/confirm", json={"remark": "已处理"})
    assert resp.get_json()["data"]["status"] == "confirmed"
    assert seen == {"alarm_id": 5, "operator": "admin", "remark": "已处理"}


def test_quality_submit_route(client, monkeypatch):
    """质检提交：请求体转发给 service。"""
    seen = {}

    def fake_submit(data, inspector):
        seen.update({"data": data, "inspector": inspector})
        return data

    monkeypatch.setattr("service.quality_service.submit_quality_check", fake_submit)
    resp = client.post("/api/quality-checks", json={"batch_no": "B1", "result": "pass"})
    assert resp.get_json()["data"]["result"] == "pass"
    assert seen["inspector"] == "admin"


def test_logs_route(client, monkeypatch):
    """日志查询：分页结构正确。"""
    monkeypatch.setattr(
        "service.log_service.query_logs", lambda filters, page, size: []
    )
    monkeypatch.setattr("service.log_service.query_logs_total", lambda filters: 0)
    resp = client.get("/api/logs")
    assert resp.get_json()["data"]["list"] == []


def test_archive_routes(client, monkeypatch):
    """冷库与车辆列表路由：分页结构正确。"""
    monkeypatch.setattr(
        "service.archive_service.list_cold_storages", lambda filters, page, size: []
    )
    monkeypatch.setattr(
        "service.archive_service.list_cold_storages_total", lambda filters: 0
    )
    monkeypatch.setattr(
        "service.archive_service.list_vehicles", lambda filters, page, size: []
    )
    monkeypatch.setattr(
        "service.archive_service.list_vehicles_total", lambda filters: 0
    )
    assert client.get("/api/cold-storages").get_json()["data"]["total"] == 0
    assert client.get("/api/vehicles").get_json()["data"]["total"] == 0


def test_transport_routes(client, monkeypatch):
    """运输路线：列表分页与状态更新路由转发。"""
    monkeypatch.setattr(
        "service.transport_service.list_routes", lambda filters, page, size: []
    )
    monkeypatch.setattr(
        "service.transport_service.list_routes_total", lambda filters: 0
    )
    seen = {}

    def fake_update(route_id, data, operator):
        seen.update({"route_id": route_id, "data": data, "operator": operator})
        return {"id": route_id, "status": data.get("status")}

    monkeypatch.setattr("service.transport_service.update_status", fake_update)

    assert client.get("/api/routes").get_json()["data"]["total"] == 0
    resp = client.put("/api/routes/3/status", json={"status": "in_progress"})
    assert resp.get_json()["data"]["id"] == 3
    assert seen["route_id"] == 3


def test_threshold_template_routes(client, monkeypatch):
    """品类阈值模板：列表、新增、详情、修改路由转发。"""
    seen = {}

    monkeypatch.setattr(
        "service.threshold_service.list_templates", lambda page, size: []
    )
    monkeypatch.setattr("service.threshold_service.list_templates_total", lambda: 0)

    def fake_create(data, operator):
        seen.update({"data": data, "operator": operator})
        return {"category": data.get("category")}

    monkeypatch.setattr("service.threshold_service.create_template", fake_create)
    monkeypatch.setattr(
        "service.threshold_service.get_template",
        lambda tid: {"id": tid, "category": "叶菜类"},
    )

    def fake_update(tid, data, operator):
        seen.update({"tid": tid, "data": data})
        return {"id": tid, **data}

    monkeypatch.setattr("service.threshold_service.update_template", fake_update)

    assert client.get("/api/threshold-templates").get_json()["data"]["total"] == 0
    resp = client.post("/api/threshold-templates", json={"category": "叶菜类"})
    assert resp.get_json()["data"]["category"] == "叶菜类"
    assert seen["operator"] == "admin"  # check_permission 被 fixture 替换为 admin
    assert client.get("/api/threshold-templates/2").get_json()["data"]["id"] == 2
    resp = client.put("/api/threshold-templates/2", json={"remark": "x"})
    assert resp.get_json()["data"]["id"] == 2
    assert seen["tid"] == 2


def test_batch_threshold_route(client, monkeypatch):
    """批次生效阈值查询：转发 service，返回三级解析结果。"""
    profile = {
        "temp_upper": 8.0,
        "temp_lower": 6.0,
        "humidity_upper": 85.0,
        "humidity_lower": 80.0,
        "threshold_source": {
            "temp_upper": "template",
            "temp_lower": "template",
            "humidity_upper": "archive",
            "humidity_lower": "archive",
        },
    }
    seen = {}

    def fake_describe(batch_no):
        seen["batch_no"] = batch_no
        return profile

    monkeypatch.setattr(
        "service.threshold_service.describe_batch_thresholds", fake_describe
    )
    resp = client.get("/api/batches/B20260001/thresholds")
    assert resp.get_json()["data"]["temp_upper"] == 8.0
    assert resp.get_json()["data"]["threshold_source"]["humidity_upper"] == "archive"
    assert seen["batch_no"] == "B20260001"
