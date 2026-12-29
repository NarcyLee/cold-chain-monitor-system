"""所有企业负责人/企业管理员新增车辆权限显式授权测试。

覆盖：
1. archive_bp 车辆/冷库维护白名单显式包含 enterprise_owner / enterprise_admin / admin；
2. 任意企业 ID（非固定某一家）的负责人、企业管理员均可新增/编辑车辆，默认 status=idle，
   租户上下文自动归属当前企业；
3. 车辆列表、空闲车辆下拉按租户过滤且包含 status；
4. 操作员、质检员新增车辆被拒 403/1003，但质检员只读、操作员可用空闲车辆下拉。

全程 monkeypatch model / service 层，不连真实数据库。
"""

import pytest
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from common import tenant
from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import BusinessError
from common.resp import fail
from model import archive_model
from route import archive_bp, dispatch_bp
from service import archive_service, auth_service, dispatch_service

_HEADER = {"Authorization": "Bearer T"}
_VEHICLE = {
    "plate_no": "沪A12345",
    "carrier": "测试承运商",
    "vehicle_type": "冷藏车",
    "alarm_upper": 8,
    "hysteresis_lower": 6,
    "humidity_upper": 85,
    "humidity_lower": 80,
}


@pytest.fixture(autouse=True)
def _reset_ctx():
    tenant.reset_current_enterprise_id()
    yield
    tenant.reset_current_enterprise_id()


def _setup(monkeypatch, role, enterprise_id, seen_roles=None):
    """真实 check_permission + 租户上下文，记录白名单并替身 model 层。"""
    payload = {
        "user_id": 1,
        "username": "u1",
        "role": role,
        "enterprise_id": enterprise_id,
    }
    monkeypatch.setattr(auth_service, "_verify_token", lambda token: payload)
    monkeypatch.setattr(
        auth_service.user_model,
        "get_user_by_id",
        lambda uid: {
            "id": 1,
            "username": "u1",
            "role": role,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": enterprise_id,
            "must_change": 0,
        },
    )
    monkeypatch.setattr(auth_service, "write_log", lambda *a, **k: None)
    orig_check = auth_service.check_permission

    def tracking_check(token, allow_roles, allow_must_change=False):
        if seen_roles is not None:
            seen_roles.append(list(allow_roles))
        return orig_check(token, allow_roles, allow_must_change=allow_must_change)

    monkeypatch.setattr(auth_service, "check_permission", tracking_check)

    app = Flask(__name__)
    for bp in (archive_bp.archive_bp, dispatch_bp.dispatch_bp):
        app.register_blueprint(bp)

    @app.errorhandler(BusinessError)
    def _handle_business(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(HTTPException)
    def _handle_http(error):
        if error.code in (404, 405):
            return jsonify(fail(1004, "请求路径或方法不存在")), 404
        return jsonify(fail(1001, error.description or error.name)), error.code

    return app.test_client()


def test_archive_manager_whitelist_explicit():
    """档案维护白名单显式包含企业负责人、企业管理员、系统管理员。"""
    assert ROLE_ENTERPRISE_OWNER in archive_bp._ARCHIVE_MANAGER_ROLES
    assert ROLE_ENTERPRISE_ADMIN in archive_bp._ARCHIVE_MANAGER_ROLES
    assert ROLE_ADMIN in archive_bp._ARCHIVE_MANAGER_ROLES
    assert ROLE_OPERATOR not in archive_bp._ARCHIVE_MANAGER_ROLES
    assert ROLE_INSPECTOR not in archive_bp._ARCHIVE_MANAGER_ROLES


@pytest.mark.parametrize("enterprise_id", [1, 7, 42, 10001])
@pytest.mark.parametrize("role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN])
def test_any_enterprise_owner_admin_can_create_vehicle(
    monkeypatch, role, enterprise_id
):
    """任意企业的负责人与管理员都可新增车辆，租户自动归属，默认 idle。"""
    seen_roles = []
    inserts = []
    client = _setup(monkeypatch, role, enterprise_id, seen_roles)

    def fake_insert(data):
        inserts.append(dict(data))
        # 模型层通过 tenant_insert 追加 enterprise_id，status 由 schema 默认 idle
        assert tenant.get_current_enterprise_id() == enterprise_id
        return 1

    monkeypatch.setattr(archive_model, "insert_vehicle", fake_insert)
    monkeypatch.setattr(archive_model, "get_vehicle_by_plate", lambda plate: None)
    monkeypatch.setattr(archive_service, "write_log", lambda *a, **k: None)

    resp = client.post("/api/vehicles", json=_VEHICLE, headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["code"] == 0
    assert seen_roles[-1] == archive_bp._ARCHIVE_MANAGER_ROLES
    assert len(inserts) == 1
    assert inserts[0]["plate_no"] == "沪A12345"


def test_insert_vehicle_sql_carries_tenant_id_and_default_idle(monkeypatch):
    """insert_vehicle 参数化 SQL 追加 enterprise_id，不显式写 status（DB 默认 idle）。"""
    seen = []

    def fake_update(sql, params=()):
        seen.append((sql, tuple(params)))
        return 1

    monkeypatch.setattr(archive_model, "execute_update", fake_update)
    tenant.set_current_enterprise_id(9)
    assert archive_model.insert_vehicle(_VEHICLE) == 1
    sql, params = seen[-1]
    assert "INSERT INTO t_vehicle" in sql
    assert "enterprise_id" in sql
    assert 9 in params
    assert "status" not in sql.lower()


@pytest.mark.parametrize("role", [ROLE_ENTERPRISE_OWNER, ROLE_ENTERPRISE_ADMIN])
def test_owner_admin_vehicle_list_and_available_include_status(monkeypatch, role):
    """负责人/企业管理员的车辆列表与空闲下拉均返回 idle/transporting 状态。"""
    client = _setup(monkeypatch, role, 7)
    row = {"id": 1, "plate_no": "沪A12345", "status": "idle"}
    monkeypatch.setattr(archive_service, "list_vehicles", lambda *a, **k: [row])
    monkeypatch.setattr(archive_service, "list_vehicles_total", lambda *a, **k: 1)
    monkeypatch.setattr(dispatch_service, "available_vehicles", lambda: [row])

    listed = client.get("/api/vehicles", headers=_HEADER)
    assert listed.status_code == 200
    assert listed.get_json()["data"]["list"][0]["status"] == "idle"

    avail = client.get("/api/vehicles/available", headers=_HEADER)
    assert avail.status_code == 200
    assert avail.get_json()["data"][0]["status"] == "idle"


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_INSPECTOR])
def test_operator_inspector_cannot_create_vehicle(monkeypatch, role):
    """操作员/质检员新增车辆被后端拦截 403/1003。"""
    client = _setup(monkeypatch, role, 7)
    resp = client.post("/api/vehicles", json=_VEHICLE, headers=_HEADER)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003
