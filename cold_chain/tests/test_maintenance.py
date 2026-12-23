"""设备维保工单单元测试（FR-22，接口 73～77）。

分层覆盖：
1. dto：必填/限长/枚举白名单/时间归一化与先后顺序；
2. service：设备存在性、时间先后（7005）、完成联动设备回写与清除逾期、
   校准到期提醒推送（复用到期逻辑与站内通知、去重）；
3. route：管理员增改/推送、操作员只读、质检员拦截、错误码映射。

全程 monkeypatch model 层与日志写入，不连真实数据库。
"""

import datetime

import pytest
from flask import Flask

from common.constants import (
    NOTIFY_CATEGORY_SYSTEM,
    NOTIFY_PRIORITY_HIGH,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import (
    BusinessError,
    CalibrationTimeOrderError,
    EquipmentNotFoundError,
    MaintenanceOrderNotFoundError,
    TimeRangeError,
    ValidationError,
)
from dto.maintenance_order_dto import (
    MaintenanceOrderCreateDTO,
    MaintenanceOrderUpdateDTO,
    MaintenanceQueryDTO,
)
from route import maintenance_bp
from service import maintenance_service

_NOW = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
_LATER = (datetime.datetime.now() + datetime.timedelta(days=180)).strftime(
    "%Y-%m-%d %H:%M:%S"
)
_EARLIER = (datetime.datetime.now() - datetime.timedelta(days=10)).strftime(
    "%Y-%m-%d %H:%M:%S"
)


def _payload(**overrides):
    base = {
        "equipment_id": 1,
        "maintenance_at": _NOW,
        "maintainer": "zhangsan",
        "content": "更换温湿度传感器并校准",
        "result": "pass",
        "next_calibration_at": _LATER,
    }
    base.update(overrides)
    return base


# -------------------- dto 层 --------------------


def test_create_dto_ok():
    """合法工单：默认状态 completed，时间归一化为秒级。"""
    values = MaintenanceOrderCreateDTO.from_dict(
        _payload(maintenance_at="2026-12-23 09:00", next_calibration_at="2027-06-23")
    ).values
    assert values["status"] == "completed"
    assert values["maintenance_at"] == "2026-12-23 09:00:00"
    assert values["next_calibration_at"] == "2027-06-23 00:00:00"


def test_create_dto_missing_field():
    """必填缺失 → 1001。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderCreateDTO.from_dict({"equipment_id": 1})


@pytest.mark.parametrize(
    "field,bad",
    [
        ("equipment_id", 0),
        ("result", "unknown"),
        ("status", "closed"),
    ],
)
def test_create_dto_invalid(field, bad):
    """非法字段（主键/结果/状态）→ 1001。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderCreateDTO.from_dict(_payload(**{field: bad}))


def test_create_dto_bad_time():
    """时间格式非法 → 4002（复用 ReportQueryDTO 统一时间口径）。"""
    with pytest.raises(TimeRangeError):
        MaintenanceOrderCreateDTO.from_dict(_payload(maintenance_at="not-a-time"))


def test_update_dto_partial():
    """修改只校验已提交字段，未提交字段不出现。"""
    values = MaintenanceOrderUpdateDTO.from_dict({"status": "completed"}).values
    assert values == {"status": "completed"}


def test_query_dto_filters():
    """查询筛选：默认全 None，合法值透传，非法枚举 → 1001。"""
    empty = MaintenanceQueryDTO.from_dict({})
    assert empty.__dict__ == {
        "equipment_id": None,
        "status": None,
        "result": None,
        "maintainer": None,
    }
    dto = MaintenanceQueryDTO.from_dict(
        {"equipment_id": "2", "status": "completed", "result": "pass"}
    )
    assert dto.equipment_id == 2
    assert dto.status == "completed"
    with pytest.raises(ValidationError):
        MaintenanceQueryDTO.from_dict({"status": "bad"})


# -------------------- service 层 --------------------


@pytest.fixture
def stub(monkeypatch):
    """替换 model 与日志，提供可变状态容器。"""
    state = {
        "equipment": {"id": 1, "code": "EQ1", "last_calibrated_at": _EARLIER},
        "order": None,
        "inserted": [],
        "equipment_updates": [],
        "notices": [],
        "logs": [],
    }

    monkeypatch.setattr(
        "model.equipment_model.get_equipment_by_id", lambda eid: state["equipment"]
    )
    monkeypatch.setattr(
        "model.equipment_model.update_equipment",
        lambda eid, fields: state["equipment_updates"].append((eid, fields)) or 1,
    )
    monkeypatch.setattr(
        "model.maintenance_order_model.get_order_by_id", lambda oid: state["order"]
    )
    monkeypatch.setattr(
        "model.maintenance_order_model.insert_order",
        lambda data: state["inserted"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.maintenance_order_model.update_order", lambda oid, fields: 1
    )
    monkeypatch.setattr(
        "model.notification_model.exists_notice",
        lambda uid, title, content: False,
    )
    monkeypatch.setattr(
        "model.notification_model.insert_notifications",
        lambda rows: state["notices"].extend(rows) or len(rows),
    )
    monkeypatch.setattr(
        "model.user_model.list_enabled_users",
        lambda: [{"id": 1, "username": "admin"}, {"id": 2, "username": "operator"}],
    )
    monkeypatch.setattr(
        "model.equipment_model.list_due_for_calibration",
        lambda days: [
            {
                "id": 1,
                "code": "EQ1",
                "name": "传感器A",
                "last_calibrated_at": _EARLIER,
                "calibrate_cycle_days": 365,
                "due_at": _EARLIER,
            }
        ],
    )
    monkeypatch.setattr(
        maintenance_service,
        "write_log",
        lambda op, typ, content, ip: state["logs"].append((op, typ, content)),
    )
    return state


def test_create_device_not_found(stub):
    """关联设备不存在 → 7001。"""
    stub["equipment"] = None
    with pytest.raises(EquipmentNotFoundError) as exc:
        maintenance_service.create_order(_payload(), "admin")
    assert exc.value.code == 7001


def test_create_time_order_invalid(stub):
    """下次校准时间不晚于维保时间 → 7005。"""
    with pytest.raises(CalibrationTimeOrderError) as exc:
        maintenance_service.create_order(
            _payload(next_calibration_at=_EARLIER), "admin"
        )
    assert exc.value.code == 7005


def test_create_pending_no_sync(stub):
    """待维保工单不联动设备回写。"""
    result = maintenance_service.create_order(_payload(status="pending"), "admin")
    assert result["created_by"] == "admin"
    assert stub["equipment_updates"] == []


def test_create_completed_syncs_equipment(stub):
    """完成态新增：联动更新设备 last_calibrated_at 与校准周期并写日志。"""
    maintenance_service.create_order(_payload(), "admin")
    assert len(stub["inserted"]) == 1
    assert len(stub["equipment_updates"]) == 1
    eid, fields = stub["equipment_updates"][0]
    assert eid == 1
    assert fields["last_calibrated_at"] == _NOW
    assert fields["calibrate_cycle_days"] >= 1
    assert stub["logs"][0][1] == "create_maintenance_order"


def test_update_not_found(stub):
    """工单不存在 → 7003。"""
    with pytest.raises(MaintenanceOrderNotFoundError) as exc:
        maintenance_service.update_order(9, {"status": "completed"}, "admin")
    assert exc.value.code == 7003


def test_update_to_completed_syncs_equipment(stub):
    """待维保改为已完成：合并时间校验后联动设备。"""
    stub["order"] = {
        "id": 1,
        "equipment_id": 1,
        "maintenance_at": _NOW,
        "maintainer": "lisi",
        "content": "校准",
        "result": "pass",
        "next_calibration_at": _LATER,
        "status": "pending",
    }
    result = maintenance_service.update_order(1, {"status": "completed"}, "admin")
    assert result["id"] == 1
    assert len(stub["equipment_updates"]) == 1
    assert stub["logs"][0][1] == "update_maintenance_order"


def test_update_merged_time_invalid(stub):
    """修改后的维保时间晚于下次校准时间 → 7005。"""
    stub["order"] = {
        "id": 1,
        "equipment_id": 1,
        "maintenance_at": _NOW,
        "next_calibration_at": _LATER,
        "status": "pending",
    }
    with pytest.raises(CalibrationTimeOrderError):
        maintenance_service.update_order(1, {"maintenance_at": _LATER}, "admin")


def test_push_notification_dedup(stub, monkeypatch):
    """校准提醒推送：携带 system/high 分类，按内容去重，已有通知跳过。"""
    seen = {"exists": False}

    def fake_exists(uid, title, content):
        return uid == 2 or seen["exists"]

    monkeypatch.setattr("model.notification_model.exists_notice", fake_exists)
    result = maintenance_service.push_calibration_due_notifications("admin", 30)
    assert result["equipments"] == 1
    assert result["pushed"] == 1
    assert stub["notices"][0]["category"] == NOTIFY_CATEGORY_SYSTEM
    assert stub["notices"][0]["priority"] == NOTIFY_PRIORITY_HIGH
    assert stub["notices"][0]["alarm_id"] == 0
    assert stub["notices"][0]["batch_no"] == ""
    # 全部已存在时不再写入
    seen["exists"] = True
    again = maintenance_service.push_calibration_due_notifications("admin", 30)
    assert again["pushed"] == 0


def test_push_notification_no_due(stub, monkeypatch):
    """无到期设备时推送 0 条。"""
    monkeypatch.setattr(
        "model.equipment_model.list_due_for_calibration", lambda days: []
    )
    result = maintenance_service.push_calibration_due_notifications("admin", 30)
    assert result == {"days_ahead": 30, "equipments": 0, "pushed": 0}


# -------------------- route 层 --------------------


@pytest.fixture
def client(monkeypatch):
    """构造仅注册工单蓝图的轻量应用，挂载统一异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(maintenance_bp.maintenance_bp)

    @app.errorhandler(BusinessError)
    def handle(error):
        return error.to_response(), error.http_status

    app.config["TESTING"] = True
    return app.test_client()


def _auth(monkeypatch, role, username="admin"):
    seen = {}

    def check(token, roles):
        seen["roles"] = roles
        return {"username": username, "role": role}

    monkeypatch.setattr("service.auth_service.check_permission", check)
    return seen


def test_list_admin_and_operator(client, monkeypatch):
    """列表接口：放行管理员与操作员只读白名单。"""
    seen = _auth(monkeypatch, ROLE_OPERATOR, "operator")
    monkeypatch.setattr("service.maintenance_service.list_orders", lambda f, p, s: [])
    monkeypatch.setattr("service.maintenance_service.list_orders_total", lambda f: 0)
    resp = client.get("/api/maintenance/orders")
    assert resp.get_json()["code"] == 0
    assert set(seen["roles"]) == {ROLE_ADMIN, ROLE_OPERATOR}


def test_inspector_excluded(client, monkeypatch):
    """质检员无工单访问入口：查询白名单不含 inspector。"""
    seen = _auth(monkeypatch, ROLE_INSPECTOR, "inspector")
    monkeypatch.setattr("service.maintenance_service.list_orders", lambda f, p, s: [])
    monkeypatch.setattr("service.maintenance_service.list_orders_total", lambda f: 0)
    client.get("/api/maintenance/orders")
    assert ROLE_INSPECTOR not in seen["roles"]


def test_create_admin_only(client, monkeypatch):
    """新增工单：仅管理员可调用。"""
    seen = _auth(monkeypatch, ROLE_ADMIN)
    monkeypatch.setattr(
        "service.maintenance_service.create_order", lambda data, op: {"code": "ok"}
    )
    resp = client.post("/api/maintenance/orders", json=_payload())
    assert resp.get_json()["code"] == 0
    assert seen["roles"] == [ROLE_ADMIN]


def test_update_admin_only(client, monkeypatch):
    """修改工单：仅管理员可调用。"""
    seen = _auth(monkeypatch, ROLE_ADMIN)
    monkeypatch.setattr(
        "service.maintenance_service.update_order", lambda oid, data, op: {"id": oid}
    )
    resp = client.put("/api/maintenance/orders/1", json={"status": "completed"})
    assert resp.get_json()["code"] == 0
    assert seen["roles"] == [ROLE_ADMIN]


def test_notify_admin_only(client, monkeypatch):
    """推送校准提醒：仅管理员，days_ahead 透传。"""
    seen = _auth(monkeypatch, ROLE_ADMIN)
    captured = {}

    def fake(operator, days_ahead):
        captured["days"] = days_ahead
        return {"days_ahead": days_ahead, "equipments": 1, "pushed": 2}

    monkeypatch.setattr(
        "service.maintenance_service.push_calibration_due_notifications", fake
    )
    resp = client.post("/api/maintenance/calibration-notify?days_ahead=15")
    assert resp.get_json()["code"] == 0
    assert captured["days"] == 15
    assert seen["roles"] == [ROLE_ADMIN]


def test_get_not_found(client, monkeypatch):
    """详情不存在 → 404 / 7003。"""
    _auth(monkeypatch, ROLE_ADMIN)
    monkeypatch.setattr("service.maintenance_service.get_order", lambda oid: None)
    resp = client.get("/api/maintenance/orders/9")
    assert resp.status_code == 404
    assert resp.get_json()["code"] == 7003


def test_service_error_status_map(client, monkeypatch):
    """service 抛 7005 按统一映射返回 422。"""
    _auth(monkeypatch, ROLE_ADMIN)
    monkeypatch.setattr(
        "service.maintenance_service.create_order",
        lambda data, op: (_ for _ in ()).throw(CalibrationTimeOrderError()),
    )
    resp = client.post("/api/maintenance/orders", json=_payload())
    assert resp.status_code == 422
    assert resp.get_json()["code"] == 7005
