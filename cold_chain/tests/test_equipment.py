"""设备台账单元测试：DTO 校验、service 规则、model 查询与 route 权限。

分层覆盖：
1. dto：必填/限长/枚举白名单/校准周期正整数；
2. service：编号唯一、存在性、校准到期状态、采集质量、溯源联动；
3. route：三角色只读放行、管理员维护、越权拦截、参数解析。

全程 monkeypatch model 层与日志写入，不连数据库。
"""

import pytest
from flask import Flask

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.exception import (
    BusinessError,
    EquipmentExistsError,
    EquipmentNotFoundError,
    ValidationError,
)
from dto.equipment_dto import EquipmentCreateDTO, EquipmentUpdateDTO
from route import equipment_bp
from service import equipment_service

# -------------------- dto 层 --------------------


def test_create_dto_ok():
    """合法设备：默认校准周期 365、状态 active。"""
    values = EquipmentCreateDTO.from_dict(
        {"code": "EQ1", "name": "传感器", "device_type": "sensor"}
    ).values
    assert values["code"] == "EQ1"
    assert values["calibrate_cycle_days"] == 365
    assert values["status"] == "active"


def test_create_dto_invalid_type():
    """非法设备类型 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        EquipmentCreateDTO.from_dict(
            {"code": "EQ1", "name": "传感器", "device_type": "robot"}
        )
    assert exc.value.code == 1001


def test_create_dto_bad_cycle():
    """校准周期非正整数 → 1001。"""
    with pytest.raises(ValidationError):
        EquipmentCreateDTO.from_dict(
            {
                "code": "EQ1",
                "name": "传感器",
                "device_type": "sensor",
                "calibrate_cycle_days": 0,
            }
        )


def test_update_dto_partial():
    """修改只校验已提交字段，未提交字段不出现。"""
    values = EquipmentUpdateDTO.from_dict({"status": "offline"}).values
    assert values == {"status": "offline"}


# -------------------- service 层 --------------------


@pytest.fixture
def stub(monkeypatch):
    """替换 model 与日志，提供可变状态容器。"""
    state = {"by_code": None, "by_id": None}

    monkeypatch.setattr(
        "model.equipment_model.get_equipment_by_code", lambda code: state["by_code"]
    )
    monkeypatch.setattr(
        "model.equipment_model.get_equipment_by_id", lambda eid: state["by_id"]
    )
    monkeypatch.setattr("model.equipment_model.insert_equipment", lambda data: 1)
    monkeypatch.setattr("model.equipment_model.update_equipment", lambda eid, fields: 1)
    monkeypatch.setattr(equipment_service, "write_log", lambda *a, **kw: None)
    return state


def test_create_duplicate_code(stub):
    """编号重复 → 7002。"""
    stub["by_code"] = {"code": "EQ1"}
    with pytest.raises(EquipmentExistsError) as exc:
        equipment_service.create_equipment(
            {"code": "EQ1", "name": "传感器", "device_type": "sensor"}, "admin"
        )
    assert exc.value.code == 7002


def test_create_ok(stub):
    """合法新增：写入 created_by 并返回档案。"""
    result = equipment_service.create_equipment(
        {"code": "EQ1", "name": "传感器", "device_type": "sensor"}, "admin"
    )
    assert result["code"] == "EQ1"
    assert result["created_by"] == "admin"


def test_update_not_found(stub):
    """设备不存在 → 7001。"""
    with pytest.raises(EquipmentNotFoundError) as exc:
        equipment_service.update_equipment(9, {"status": "offline"}, "admin")
    assert exc.value.code == 7001


def test_calibration_due_flags_overdue(monkeypatch):
    """校准到期：过期条目 overdue=True，未过期 False。"""
    from datetime import datetime, timedelta

    past = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    future = (datetime.now() + timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    monkeypatch.setattr(
        "model.equipment_model.list_due_for_calibration",
        lambda days: [
            {
                "id": 1,
                "code": "EQ1",
                "name": "A",
                "last_calibrated_at": past,
                "calibrate_cycle_days": 365,
                "due_at": past,
            },
            {
                "id": 2,
                "code": "EQ2",
                "name": "B",
                "last_calibrated_at": future,
                "calibrate_cycle_days": 365,
                "due_at": future,
            },
        ],
    )
    result = equipment_service.calibration_due(30)
    assert result["items"][0]["overdue"] is True
    assert result["items"][1]["overdue"] is False


def test_equipment_by_batch(monkeypatch):
    """溯源联动：按批次反查设备原样返回。"""
    monkeypatch.setattr(
        "model.equipment_model.list_by_batch",
        lambda no: [{"code": "EQ1", "current_batch_no": no}],
    )
    items = equipment_service.equipment_by_batch("B001")
    assert items[0]["current_batch_no"] == "B001"


# -------------------- route 层 --------------------


@pytest.fixture
def client(monkeypatch):
    """构造仅注册设备蓝图的轻量应用，挂载统一异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(equipment_bp.equipment_bp)

    @app.errorhandler(BusinessError)
    def handle(error):
        return error.to_response(), error.http_status

    app.config["TESTING"] = True
    return app.test_client()


def test_list_all_roles(client, monkeypatch):
    """台账列表：质检员可读，放行三角色白名单。"""
    seen = {}

    def check(token, roles):
        seen["roles"] = roles
        return {"username": "inspector", "role": ROLE_INSPECTOR}

    monkeypatch.setattr("service.auth_service.check_permission", check)
    monkeypatch.setattr("service.equipment_service.list_equipment", lambda f, p, s: [])
    monkeypatch.setattr("service.equipment_service.list_equipment_total", lambda f: 0)
    resp = client.get("/api/equipment")
    assert resp.get_json()["code"] == 0
    assert set(seen["roles"]) == {ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR}


def test_create_admin_only(client, monkeypatch):
    """新增设备：放行角色仅管理员。"""
    seen = {}

    def check(token, roles):
        seen["roles"] = roles
        return {"username": "admin", "role": ROLE_ADMIN}

    monkeypatch.setattr("service.auth_service.check_permission", check)
    monkeypatch.setattr(
        "service.equipment_service.create_equipment",
        lambda data, op: {"code": data["code"]},
    )
    resp = client.post("/api/equipment", json={"code": "EQ1"})
    assert resp.get_json()["code"] == 0
    assert seen["roles"] == [ROLE_ADMIN]


def test_get_not_found(client, monkeypatch):
    """详情不存在 → 404 / 7001。"""
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "admin", "role": ROLE_ADMIN},
    )
    monkeypatch.setattr("service.equipment_service.get_equipment", lambda eid: None)
    resp = client.get("/api/equipment/9")
    assert resp.status_code == 404
    assert resp.get_json()["code"] == 7001


def test_calibration_due_route(client, monkeypatch):
    """校准到期接口：days_ahead 参数传给 service。"""
    seen = {}

    def fake(days):
        seen["days"] = days
        return {"days_ahead": days, "items": []}

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "admin", "role": ROLE_ADMIN},
    )
    monkeypatch.setattr("service.equipment_service.calibration_due", fake)
    resp = client.get("/api/equipment/calibration-due?days_ahead=15")
    assert resp.get_json()["code"] == 0
    assert seen["days"] == 15


def test_quality_route(client, monkeypatch):
    """质量统计接口：device_type 筛选透传。"""
    seen = {}

    def fake(device_type):
        seen["device_type"] = device_type
        return []

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, roles: {"username": "admin", "role": ROLE_ADMIN},
    )
    monkeypatch.setattr("service.equipment_service.collection_quality", fake)
    resp = client.get("/api/equipment/quality?device_type=sensor")
    assert resp.get_json()["code"] == 0
    assert seen["device_type"] == "sensor"
