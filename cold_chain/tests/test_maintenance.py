"""设备维保工单单元测试（FR-22，接口 73～77，新口径：维保申请 + 维保结果合一）。

分层覆盖：
1. dto：维保申请必填/限长且忽略客户端维保结果或状态；审核办结必填维保字段与时间先后；
   驳回须填审核意见；查询筛选枚举；
2. service：设备存在性（7001）、申请落库为待审核且不联动设备、审核不存在（7003）、
   非待审核不可审核（7004）、办结联动回写设备并写日志、时间先后（7005）、驳回不联动设备、
   校准到期提醒推送（复用到期逻辑与站内通知、去重）；
3. route：列表/详情管理员与操作员只读、新建操作员+管理员系可调用、审核仅管理员系、
   质检员拦截、错误码映射。

全程 monkeypatch model 层与日志写入，不连真实数据库。
"""

import datetime

import pytest
from flask import Flask

from common.constants import (
    MAINTENANCE_STATUS_COMPLETED,
    MAINTENANCE_STATUS_PENDING,
    MAINTENANCE_STATUS_REJECTED,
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
    MaintenanceStatusError,
    TimeRangeError,
    ValidationError,
)
from dto.maintenance_order_dto import (
    MaintenanceOrderCreateDTO,
    MaintenanceOrderReviewDTO,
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


def _create_payload(**overrides):
    base = {"equipment_id": 1, "issue": "压缩机温度异常，制冷不足"}
    base.update(overrides)
    return base


def _review_complete_payload(**overrides):
    base = {
        "review_status": MAINTENANCE_STATUS_COMPLETED,
        "maintenance_at": _NOW,
        "maintainer": "zhangsan",
        "content": "更换温湿度传感器并校准",
        "result": "pass",
        "next_calibration_at": _LATER,
        "review_comment": "同意办结",
    }
    base.update(overrides)
    return base


# -------------------- dto 层 --------------------


def test_create_dto_ok():
    """合法维保申请：只提取设备与异常描述。"""
    values = MaintenanceOrderCreateDTO.from_dict(_create_payload()).values
    assert values == {"equipment_id": 1, "issue": "压缩机温度异常，制冷不足"}


def test_create_dto_ignores_client_result_and_status():
    """客户端传入维保结果/完成状态被忽略，操作员不能填写维保结果与审核状态。"""
    values = MaintenanceOrderCreateDTO.from_dict(
        _create_payload(
            result="pass",
            status="completed",
            review_status="completed",
            content="客户端伪造维保内容",
        )
    ).values
    assert set(values.keys()) == {"equipment_id", "issue"}


@pytest.mark.parametrize("field", ["equipment_id", "issue"])
def test_create_dto_required(field):
    """设备主键、异常描述必填（1001）。"""
    data = _create_payload()
    data.pop(field)
    with pytest.raises(ValidationError):
        MaintenanceOrderCreateDTO.from_dict(data)


def test_create_dto_invalid():
    """设备主键非正、异常描述超长 → 1001。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderCreateDTO.from_dict(_create_payload(equipment_id=0))
    with pytest.raises(ValidationError):
        MaintenanceOrderCreateDTO.from_dict(_create_payload(issue="x" * 513))


def test_review_dto_completed_ok():
    """审核办结：维保字段齐全，时间归一化为秒级。"""
    values = MaintenanceOrderReviewDTO.from_dict(
        _review_complete_payload(
            maintenance_at="2026-12-23 09:00", next_calibration_at="2027-06-23"
        )
    ).values
    assert values["review_status"] == MAINTENANCE_STATUS_COMPLETED
    assert values["maintenance_at"] == "2026-12-23 09:00:00"
    assert values["next_calibration_at"] == "2027-06-23 00:00:00"
    assert values["result"] == "pass"


@pytest.mark.parametrize(
    "field",
    ["maintenance_at", "maintainer", "content", "result", "next_calibration_at"],
)
def test_review_dto_completed_missing_field(field):
    """办结时维保时间/维保人/维保内容/维保结果/下次校准时间必填（1001）。"""
    data = _review_complete_payload()
    data.pop(field)
    with pytest.raises(ValidationError):
        MaintenanceOrderReviewDTO.from_dict(data)


def test_review_dto_completed_invalid_result():
    """办结时维保结果须在 pass/fail 白名单内（1001）。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderReviewDTO.from_dict(_review_complete_payload(result="ok"))


def test_review_dto_bad_time():
    """时间格式非法 → 4002。"""
    with pytest.raises(TimeRangeError):
        MaintenanceOrderReviewDTO.from_dict(
            _review_complete_payload(maintenance_at="not-a-time")
        )


def test_review_dto_rejected_requires_comment():
    """驳回必须填写审核意见（1001）。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderReviewDTO.from_dict(
            {"review_status": MAINTENANCE_STATUS_REJECTED}
        )


def test_review_dto_rejected_ok():
    """驳回填写审核意见后合法，不要求维保字段。"""
    values = MaintenanceOrderReviewDTO.from_dict(
        {"review_status": MAINTENANCE_STATUS_REJECTED, "review_comment": "非设备故障"}
    ).values
    assert values["review_status"] == MAINTENANCE_STATUS_REJECTED
    assert values["review_comment"] == "非设备故障"


def test_review_dto_invalid_status():
    """审核目标限 completed/rejected，pending 不得作为审核结果（1001）。"""
    with pytest.raises(ValidationError):
        MaintenanceOrderReviewDTO.from_dict(
            {"review_status": MAINTENANCE_STATUS_PENDING}
        )


def test_query_dto_filters():
    """查询筛选：默认全 None，合法值透传，非法审核状态 → 1001。"""
    empty = MaintenanceQueryDTO.from_dict({})
    assert empty.__dict__ == {
        "equipment_id": None,
        "review_status": None,
        "result": None,
        "maintainer": None,
        "applicant": None,
    }
    dto = MaintenanceQueryDTO.from_dict(
        {"equipment_id": "2", "review_status": "completed", "result": "pass"}
    )
    assert dto.equipment_id == 2
    assert dto.review_status == "completed"
    with pytest.raises(ValidationError):
        MaintenanceQueryDTO.from_dict({"review_status": "bad"})


# -------------------- service 层 --------------------


@pytest.fixture
def stub(monkeypatch):
    """替换 model 与日志，提供可变状态容器。"""
    state = {
        "equipment": {"id": 1, "code": "EQ1", "last_calibrated_at": _EARLIER},
        "order": None,
        "inserted": [],
        "order_updates": [],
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
        "model.maintenance_order_model.update_order",
        lambda oid, fields: state["order_updates"].append((oid, fields)) or 1,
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
        maintenance_service.create_order(_create_payload(), "operator01")
    assert exc.value.code == 7001


def test_create_pending_application(stub):
    """操作员提交申请：申请人取当前账号、状态固定待审核、不联动设备并写日志。"""
    result = maintenance_service.create_order(_create_payload(), "operator01")
    assert result["applicant"] == "operator01"
    assert result["review_status"] == MAINTENANCE_STATUS_PENDING
    assert result["issue"] == "压缩机温度异常，制冷不足"
    assert stub["inserted"][0]["review_status"] == MAINTENANCE_STATUS_PENDING
    assert stub["equipment_updates"] == []
    assert stub["logs"][0][1] == "create_maintenance_order"


def test_review_not_found(stub):
    """工单不存在 → 7003。"""
    with pytest.raises(MaintenanceOrderNotFoundError) as exc:
        maintenance_service.review_order(9, _review_complete_payload(), "admin")
    assert exc.value.code == 7003


@pytest.mark.parametrize(
    "status", [MAINTENANCE_STATUS_COMPLETED, MAINTENANCE_STATUS_REJECTED]
)
def test_review_non_pending_status(stub, status):
    """仅待审核工单可审核，已办结/已驳回再次审核 → 7004。"""
    stub["order"] = {"id": 1, "equipment_id": 1, "review_status": status}
    with pytest.raises(MaintenanceStatusError) as exc:
        maintenance_service.review_order(
            1, {"review_status": "rejected", "review_comment": "x"}, "admin"
        )
    assert exc.value.code == 7004
    assert stub["order_updates"] == []


def test_review_completed_syncs_equipment(stub):
    """管理员审核办结：填写维保内容/结果与审核信息，联动回写设备并写日志。"""
    stub["order"] = {
        "id": 1,
        "equipment_id": 1,
        "review_status": MAINTENANCE_STATUS_PENDING,
    }
    result = maintenance_service.review_order(1, _review_complete_payload(), "admin")
    assert result["review_status"] == MAINTENANCE_STATUS_COMPLETED
    assert result["equipment_code"] == "EQ1"
    fields = stub["order_updates"][0][1]
    assert fields["review_status"] == MAINTENANCE_STATUS_COMPLETED
    assert fields["reviewer"] == "admin"
    assert fields["review_comment"] == "同意办结"
    assert fields["reviewed_at"]
    assert fields["content"] == "更换温湿度传感器并校准"
    assert len(stub["equipment_updates"]) == 1
    eid, eq_fields = stub["equipment_updates"][0]
    assert eid == 1
    assert eq_fields["last_calibrated_at"] == _NOW
    assert eq_fields["calibrate_cycle_days"] >= 1
    assert stub["logs"][0][1] == "review_maintenance_order"


def test_review_completed_time_invalid(stub):
    """办结时下次校准时间不晚于维保时间 → 7005，不更新。"""
    stub["order"] = {
        "id": 1,
        "equipment_id": 1,
        "review_status": MAINTENANCE_STATUS_PENDING,
    }
    with pytest.raises(CalibrationTimeOrderError) as exc:
        maintenance_service.review_order(
            1, _review_complete_payload(next_calibration_at=_EARLIER), "admin"
        )
    assert exc.value.code == 7005
    assert stub["order_updates"] == []


def test_review_rejected_no_sync(stub):
    """管理员驳回：记录审核人/意见/时间，不联动设备。"""
    stub["order"] = {
        "id": 1,
        "equipment_id": 1,
        "review_status": MAINTENANCE_STATUS_PENDING,
    }
    result = maintenance_service.review_order(
        1,
        {"review_status": MAINTENANCE_STATUS_REJECTED, "review_comment": "非设备故障"},
        "admin",
    )
    assert result["review_status"] == MAINTENANCE_STATUS_REJECTED
    fields = stub["order_updates"][0][1]
    assert fields["reviewer"] == "admin"
    assert fields["review_comment"] == "非设备故障"
    assert stub["equipment_updates"] == []
    assert stub["logs"][0][1] == "review_maintenance_order"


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


def test_create_operator_and_admin(client, monkeypatch):
    """提交维保申请：操作员与管理员系均可调用。"""
    seen = _auth(monkeypatch, ROLE_OPERATOR, "operator01")
    monkeypatch.setattr(
        "service.maintenance_service.create_order",
        lambda data, op: {"equipment_id": data["equipment_id"], "applicant": op},
    )
    resp = client.post("/api/maintenance/orders", json=_create_payload())
    assert resp.get_json()["code"] == 0
    assert set(seen["roles"]) == {ROLE_OPERATOR, ROLE_ADMIN}


def test_review_admin_only(client, monkeypatch):
    """审核维保工单（办结/驳回）：仅管理员系可调用。"""
    seen = _auth(monkeypatch, ROLE_ADMIN)
    monkeypatch.setattr(
        "service.maintenance_service.review_order",
        lambda oid, data, op: {"id": oid, "review_status": data["review_status"]},
    )
    resp = client.put(
        "/api/maintenance/orders/1",
        json={"review_status": "rejected", "review_comment": "x"},
    )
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
        "service.maintenance_service.review_order",
        lambda oid, data, op: (_ for _ in ()).throw(CalibrationTimeOrderError()),
    )
    resp = client.put("/api/maintenance/orders/1", json=_review_complete_payload())
    assert resp.status_code == 422
    assert resp.get_json()["code"] == 7005
