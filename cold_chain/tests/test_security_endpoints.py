"""接口鉴权集成测试：所有 /api 接口未登录必须 401，角色越权必须 403。

本文件不连接数据库：
1. 未登录场景在权限校验阶段即返回，不会进入业务层；
2. 越权场景同样在权限校验阶段拦截；
3. 需要进入业务层的用例，通过 monkeypatch 替换对应 service 函数。

测试目标：防止新增接口遗漏 ``check_permission``，以及读接口被匿名访问。
"""

import re

import pytest
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from common.constants import (
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import BusinessError
from common.resp import fail
from route import (
    account_bp,
    archive_bp,
    auth_bp,
    batch_bp,
    log_bp,
    monitor_bp,
    notification_bp,
    quality_bp,
    report_bp,
    transport_bp,
)

_API_BLUEPRINTS = (
    auth_bp.auth_bp,
    account_bp.account_bp,
    archive_bp.archive_bp,
    batch_bp.batch_bp,
    monitor_bp.monitor_bp,
    quality_bp.quality_bp,
    log_bp.log_bp,
    transport_bp.transport_bp,
    report_bp.report_bp,
    notification_bp.notification_bp,
)


def _build_app():
    """构造仅含 API 蓝图与统一异常处理的应用。"""
    app = Flask(__name__)
    for blueprint in _API_BLUEPRINTS:
        app.register_blueprint(blueprint)

    @app.errorhandler(BusinessError)
    def handle_business(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def handle_http(error):
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    @app.errorhandler(Exception)
    def handle_unexpected(error):  # noqa: ARG001
        return jsonify(fail(1005, "服务端内部错误")), 500

    return app


@pytest.fixture
def client():
    """返回测试客户端。"""
    return _build_app().test_client()


def _concrete_path(rule):
    """把 <int:id> / <batch_no> 等占位符替换为可请求的具体值。"""
    path = re.sub(r"<int:[^>]+>", "1", rule)
    path = re.sub(r"<[^>]+>", "B1", path)
    return path


def _protected_endpoints():
    """枚举除公开入口外的全部 /api 接口，返回 (方法, 路径) 列表。

    FR-24 新增发送验证码 / 验证码登录 / 忘记密码三个匿名公开入口，纳入白名单，
    其余全部接口的 401 断言不变。
    """
    public_api = {
        "/api/auth/login",
        "/api/auth/sms-code",
        "/api/auth/sms-login",
        "/api/auth/reset-password",
    }
    app = _build_app()
    endpoints = []
    for rule in app.url_map.iter_rules():
        if not str(rule.rule).startswith("/api"):
            continue
        if rule.rule in public_api:
            continue
        methods = sorted(rule.methods - {"HEAD", "OPTIONS"})
        for method in methods:
            endpoints.append((method, _concrete_path(rule.rule)))
    return endpoints


_PROTECTED = _protected_endpoints()


def test_endpoint_inventory_not_empty():
    """接口清单非空，且覆盖新增的运输、报表、通知接口。"""
    paths = {path for _, path in _PROTECTED}
    assert "/api/routes" in paths
    assert "/api/reports/export" in paths
    assert "/api/notifications" in paths
    assert len(_PROTECTED) >= 30


@pytest.mark.parametrize("method,path", _PROTECTED)
def test_all_api_endpoints_require_login(client, method, path):
    """未携带 token 访问任何受保护接口 → 401 / 1002。"""
    response = _open(client, method, path)
    body = response.get_json()
    assert response.status_code == 401, "%s %s 未拦截匿名访问" % (method, path)
    assert body["code"] == 1002


def _login_as(monkeypatch, role):
    """让权限校验以指定角色通过，返回该角色 payload。"""
    payload = {"user_id": 7, "username": "tester", "role": role}
    monkeypatch.setattr("service.auth_service._verify_token", lambda token: payload)
    monkeypatch.setattr(
        "model.user_model.get_user_by_id",
        lambda user_id: {
            "id": 7,
            "username": "tester",
            "role": role,
            "status": STATUS_USER_ENABLED,
        },
    )
    monkeypatch.setattr("service.auth_service.write_log", lambda *args: None)
    return payload


_HEADER = {"Authorization": "Bearer T"}


def _open(client, method, path, headers=None):
    """统一发起请求：写接口补充空 JSON，避免 415 提前于权限校验。"""
    kwargs = {"method": method, "headers": headers}
    if method in ("POST", "PUT"):
        kwargs["json"] = {}
    return client.open(path, **kwargs)


# (角色, 方法, 路径, 说明)：均为角色权限矩阵中明确不允许的组合
_FORBIDDEN_CASES = [
    (ROLE_OPERATOR, "GET", "/api/accounts", "操作员不可查账号"),
    (ROLE_OPERATOR, "POST", "/api/accounts", "操作员不可建账号"),
    (ROLE_OPERATOR, "GET", "/api/logs", "操作员不可查日志"),
    (ROLE_OPERATOR, "GET", "/api/cold-storages", "操作员不可查档案"),
    (ROLE_OPERATOR, "GET", "/api/vehicles", "操作员不可查车辆档案"),
    (ROLE_INSPECTOR, "POST", "/api/batches", "质检员不可新建批次"),
    (ROLE_INSPECTOR, "POST", "/api/batches/1/inbound", "质检员不可入库"),
    (ROLE_INSPECTOR, "POST", "/api/alarms/1/confirm", "质检员不可确认告警"),
    (ROLE_OPERATOR, "POST", "/api/quality-checks", "操作员不可提交质检"),
    (ROLE_OPERATOR, "GET", "/api/quality-checks", "操作员不可查质检单"),
    (ROLE_INSPECTOR, "GET", "/api/reports/export", "质检员不可导出报表"),
    (ROLE_ADMIN, "POST", "/api/batches", "管理员对批次只读"),
]


@pytest.mark.parametrize("role,method,path,reason", _FORBIDDEN_CASES)
def test_role_forbidden_matrix(client, monkeypatch, role, method, path, reason):
    """越权访问统一返回 403 / 1003。"""
    _login_as(monkeypatch, role)
    response = _open(client, method, path, headers=_HEADER)
    body = response.get_json()
    assert response.status_code == 403, reason
    assert body["code"] == 1003


def test_notification_ignores_user_id_query_param(client, monkeypatch):
    """通知接口只认 token 中的 user_id，查询参数中的 user_id 不生效。"""
    _login_as(monkeypatch, ROLE_OPERATOR)
    seen = {}

    def fake_list(filters, page, page_size, user_id):
        seen["user_id"] = user_id
        return []

    monkeypatch.setattr("service.notification_service.list_notifications", fake_list)
    monkeypatch.setattr(
        "service.notification_service.list_notifications_total",
        lambda filters, user_id: 0,
    )
    response = client.get("/api/notifications?user_id=999", headers=_HEADER)
    assert response.status_code == 200
    assert seen["user_id"] == 7


def test_login_rate_limited(client, monkeypatch):
    """登录接口超过窗口阈值 → 429 / 1006。"""
    monkeypatch.setattr(
        "route.auth_bp.get_rate_limit_config",
        lambda: {"login_max_attempts": 1, "login_window_seconds": 60},
    )
    monkeypatch.setattr(
        "service.auth_service.login",
        lambda username, password, ip: {"token": "T", "user": {}},
    )
    first = client.post("/api/auth/login", json={"username": "a", "password": "b"})
    second = client.post("/api/auth/login", json={"username": "a", "password": "b"})
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.get_json()["code"] == 1006


def test_logout_requires_token(client):
    """匿名调用登出 → 401 / 1002。"""
    response = client.post("/api/auth/logout")
    assert response.status_code == 401
    assert response.get_json()["code"] == 1002
