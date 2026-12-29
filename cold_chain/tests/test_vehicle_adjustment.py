"""车辆温湿度调节申请单单测（新增能力，不改动既有基线）。

覆盖：
- DTO 目标区间四值必填、可选关联批次与备注；
- service 申请提交（车辆属本企业、目标区间 L < H、无重复调节中申请）、
  完成调节（更新车辆阈值并置 completed）、列表；
- 调节中车辆经 archive_model NOT EXISTS 守卫不可出库、不出现在空闲列表；
- bp 权限（操作员/管理员/负责人可写、企业管理员与质检员只读）与错误码映射。
全程 monkeypatch model / service 层，不连真实数据库。
"""

import pytest
from flask import Flask, jsonify

from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import (
    BusinessError,
    ForbiddenError,
    ThresholdConfigError,
    VehicleAdjustmentExistsError,
    VehicleAdjustmentNotFoundError,
    VehicleBindingError,
)
from common.resp import fail
from dto.vehicle_adjustment_dto import VehicleAdjustmentCreateDTO
from model import archive_model, vehicle_adjustment_model
from service import vehicle_adjustment_service

_CREATE_OK = {
    "vehicle_id": 8,
    "target_temp_lower": -18.0,
    "target_temp_upper": -15.0,
    "target_humidity_lower": 75.0,
    "target_humidity_upper": 85.0,
    "remark": "冷冻品提前预冷",
}


@pytest.fixture(autouse=True)
def _stub(monkeypatch):
    state = {
        "vehicle": {"id": 8, "plate_no": "沪B·D8866", "status": "idle"},
        "adjusting": {},
        "records": {},
        "inserted": [],
        "completed": [],
        "logs": [],
    }
    monkeypatch.setattr(
        archive_model,
        "get_vehicle_by_id",
        lambda vid: state["vehicle"] if vid == 8 else None,
    )
    monkeypatch.setattr(
        vehicle_adjustment_model,
        "has_adjusting",
        lambda vid: state["adjusting"].get(vid, False),
    )
    monkeypatch.setattr(
        vehicle_adjustment_model,
        "insert_adjustment",
        lambda rec: state["inserted"].append(rec) or 1,
    )

    def fake_get(aid):
        return state["records"].get(aid)

    monkeypatch.setattr(vehicle_adjustment_model, "get_adjustment_by_id", fake_get)

    def fake_complete(aid, vid, fields, operator):
        state["completed"].append((aid, vid, fields, operator))
        return True

    monkeypatch.setattr(vehicle_adjustment_model, "complete_adjustment", fake_complete)
    monkeypatch.setattr(
        vehicle_adjustment_service, "write_log", lambda *a, **k: state["logs"].append(a)
    )
    return state


# ---------------- DTO ----------------


def test_create_dto_ok():
    """目标区间四值必填并归一化为 float。"""
    dto = VehicleAdjustmentCreateDTO.from_dict(_CREATE_OK)
    assert dto.values["vehicle_id"] == 8
    assert dto.values["target_temp_lower"] == -18.0
    assert dto.values["remark"] == "冷冻品提前预冷"


def test_create_dto_missing_target_field():
    """缺目标湿度下限 → 1001。"""
    data = dict(_CREATE_OK)
    data.pop("target_humidity_lower")
    with pytest.raises(BusinessError) as exc:
        VehicleAdjustmentCreateDTO.from_dict(data)
    assert exc.value.code == 1001


# ---------------- service：申请提交 ----------------


def test_request_adjustment_ok(_stub):
    """合法申请：写入 adjusting 单并记录日志。"""
    result = vehicle_adjustment_service.request_adjustment(_CREATE_OK, "operator01")
    assert result["status"] == "adjusting"
    assert len(_stub["inserted"]) == 1
    assert _stub["inserted"][0]["applicant"] == "operator01"
    assert len(_stub["logs"]) == 1


def test_request_adjustment_vehicle_not_found(_stub):
    """车辆不存在或非本企业 → 3007。"""
    with pytest.raises(VehicleBindingError) as exc:
        vehicle_adjustment_service.request_adjustment(
            dict(_CREATE_OK, vehicle_id=99), "operator01"
        )
    assert exc.value.code == 3007
    assert _stub["inserted"] == []


def test_request_adjustment_duplicate(_stub):
    """同一车辆已有调节中申请 → 3019。"""
    _stub["adjusting"][8] = True
    with pytest.raises(VehicleAdjustmentExistsError) as exc:
        vehicle_adjustment_service.request_adjustment(_CREATE_OK, "operator01")
    assert exc.value.code == 3019


def test_request_adjustment_invalid_temp_range(_stub):
    """目标温度 L >= H → 3003。"""
    with pytest.raises(ThresholdConfigError):
        vehicle_adjustment_service.request_adjustment(
            dict(_CREATE_OK, target_temp_lower=5.0, target_temp_upper=3.0), "operator01"
        )
    assert _stub["inserted"] == []


def test_request_adjustment_invalid_humidity_range(_stub):
    """目标湿度 L >= H → 3003。"""
    with pytest.raises(ThresholdConfigError):
        vehicle_adjustment_service.request_adjustment(
            dict(_CREATE_OK, target_humidity_lower=90.0, target_humidity_upper=85.0),
            "operator01",
        )
    assert _stub["inserted"] == []


# ---------------- service：完成调节 ----------------


def test_complete_adjustment_ok(_stub):
    """完成调节：按目标区间更新车辆阈值并置 completed。"""
    _stub["records"][3] = dict(
        _CREATE_OK, id=3, status="adjusting", applicant="operator01"
    )
    result = vehicle_adjustment_service.complete_adjustment(3, "operator01")
    assert result["status"] == "completed"
    assert _stub["completed"][0][0] == 3
    assert _stub["completed"][0][2] == {
        "alarm_upper": -15.0,
        "hysteresis_lower": -18.0,
        "humidity_upper": 85.0,
        "humidity_lower": 75.0,
    }


def test_complete_adjustment_not_found(_stub):
    """申请单不存在或不属于本企业 → 3018。"""
    with pytest.raises(VehicleAdjustmentNotFoundError) as exc:
        vehicle_adjustment_service.complete_adjustment(99, "operator01")
    assert exc.value.code == 3018


def test_complete_adjustment_already_completed(_stub):
    """重复完成调节 → 3018。"""
    _stub["records"][3] = dict(_CREATE_OK, id=3, status="completed")
    with pytest.raises(VehicleAdjustmentNotFoundError) as exc:
        vehicle_adjustment_service.complete_adjustment(3, "operator01")
    assert exc.value.code == 3018


# ---------------- model：调节中车辆守卫 SQL ----------------


def test_idle_vehicle_sql_excludes_adjusting(monkeypatch):
    """空闲车辆查询 SQL 带 NOT EXISTS 守卫，排除调节中车辆。"""
    seen = {}

    def fake_query(sql, params=()):
        seen["sql"] = sql
        seen["params"] = tuple(params)
        return []

    monkeypatch.setattr(archive_model, "execute_query", fake_query)
    archive_model.list_idle_vehicles()
    assert "NOT EXISTS" in seen["sql"]
    assert "t_vehicle_adjustment" in seen["sql"]
    assert "adjusting" in seen["params"]


# ---------------- bp：权限与错误码 ----------------


def _client(monkeypatch, role):
    app = Flask(__name__)
    from route import vehicle_adjustment_bp

    app.register_blueprint(vehicle_adjustment_bp.vehicle_adjustment_bp)

    @app.errorhandler(BusinessError)
    def _handle(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(404)
    def _404(_e):
        return jsonify(fail(1004, "请求路径或方法不存在")), 404

    def fake_check(token, allow_roles):
        # 企业负责人本企业全权限放行；其余按白名单
        if role == ROLE_ENTERPRISE_OWNER or role in allow_roles:
            return {"username": "u1", "role": role}
        raise ForbiddenError()

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return app.test_client()


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_ADMIN, ROLE_ENTERPRISE_OWNER])
def test_write_allowed_for_operator_admin_owner(monkeypatch, role):
    """操作员、管理员、企业负责人可提交调节申请。"""
    seen = {}
    monkeypatch.setattr(
        vehicle_adjustment_service,
        "request_adjustment",
        lambda data, op: seen.update({"op": op}) or {"status": "adjusting"},
    )
    resp = _client(monkeypatch, role).post(
        "/api/vehicle-adjustments",
        json=_CREATE_OK,
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 200
    assert seen["op"] == "u1"


@pytest.mark.parametrize("role", [ROLE_ENTERPRISE_ADMIN, ROLE_INSPECTOR])
def test_write_denied_for_enterprise_admin_inspector(monkeypatch, role):
    """企业管理员、质检员不可提交调节申请（403/1003）。"""
    monkeypatch.setattr(
        vehicle_adjustment_service,
        "request_adjustment",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应调用")),
    )
    resp = _client(monkeypatch, role).post(
        "/api/vehicle-adjustments",
        json=_CREATE_OK,
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


def test_complete_endpoint_allowed(monkeypatch):
    """完成调节接口对操作员放行。"""
    monkeypatch.setattr(
        vehicle_adjustment_service,
        "complete_adjustment",
        lambda aid, op: {"id": aid, "status": "completed"},
    )
    resp = _client(monkeypatch, ROLE_OPERATOR).post(
        "/api/vehicle-adjustments/3/complete",
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["status"] == "completed"


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_ADMIN, ROLE_INSPECTOR])
def test_list_readonly_for_all_roles(monkeypatch, role):
    """调节申请列表对所有已登录角色只读。"""
    monkeypatch.setattr(
        vehicle_adjustment_service, "list_adjustments", lambda *a, **k: []
    )
    monkeypatch.setattr(
        vehicle_adjustment_service, "list_adjustments_total", lambda *a, **k: 0
    )
    resp = _client(monkeypatch, role).get(
        "/api/vehicle-adjustments", headers={"Authorization": "Bearer T"}
    )
    assert resp.status_code == 200
