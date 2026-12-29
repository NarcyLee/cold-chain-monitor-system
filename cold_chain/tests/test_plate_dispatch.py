"""车牌号绑定与温湿度阈值筛选单测（追加能力，不改动既有 1061 条基线）。

覆盖：
- DispatchDTO 支持 plate_no 与 vehicle_id 双入口、兼容旧 vehicle_id 校验；
- VehicleFilterDTO 筛选参数校验；
- service 车牌号解析串接车辆档案、阈值筛选口径（车辆告警上限 ≤ 要求上限）、
  批次生效阈值 / 手动阈值优先级、多租户与空闲校验；
- bp /api/vehicles/available 筛选参数透传、/dispatch 接受 plate_no。
全程 monkeypatch model / service 层，不连真实数据库。
"""

import pytest
from flask import Flask, jsonify

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import (
    BusinessError,
    ForbiddenError,
    ThresholdConfigError,
    VehicleOccupiedError,
)
from common.resp import fail
from dto.dispatch_dto import DispatchDTO, VehicleFilterDTO
from model import archive_model, batch_model
from service import dispatch_service

_DISPATCH_PLATE = {
    "plate_no": "沪B·D8866",
    "origin": "上海冷库",
    "destination": "杭州仓",
    "waypoints": "苏州",
    "location": "杭州仓",
}

_VEHICLES = [
    {
        "id": 7,
        "plate_no": "沪B·D8866",
        "carrier": "盒马冷链物流",
        "vehicle_type": "冷藏车",
        "status": "idle",
        "alarm_upper": 8.0,
        "hysteresis_lower": 6.0,
        "humidity_upper": 85.0,
        "humidity_lower": 80.0,
    },
    {
        "id": 8,
        "plate_no": "沪B·E9999",
        "carrier": "盒马冷链物流",
        "vehicle_type": "常温车",
        "status": "idle",
        "alarm_upper": 15.0,
        "hysteresis_lower": 12.0,
        "humidity_upper": 90.0,
        "humidity_lower": 85.0,
    },
]


@pytest.fixture(autouse=True)
def _stub(monkeypatch):
    """组装 dispatch_service 依赖的替身，默认两个空闲车辆与在库批次。"""
    state = {
        "batch": {"id": 1, "batch_no": "B1", "status": BATCH_STATUS_IN_STORAGE},
        "vehicles": [dict(v) for v in _VEHICLES],
        "assigned": [],
        "released": [],
        "routes": [],
        "transfers": [],
        "logs": [],
        "profile": {
            "temp_lower": 5.0,
            "temp_upper": 10.0,
            "humidity_lower": 78.0,
            "humidity_upper": 88.0,
        },
        "profile_error": None,
    }

    monkeypatch.setattr(
        batch_model, "get_batch_by_id", lambda bid: state["batch"] if bid == 1 else None
    )
    monkeypatch.setattr(
        archive_model,
        "list_idle_vehicles",
        lambda: [dict(v) for v in state["vehicles"]],
    )
    monkeypatch.setattr(
        archive_model,
        "get_idle_vehicle_by_plate",
        lambda plate: next(
            (dict(v) for v in state["vehicles"] if v["plate_no"] == plate), None
        ),
    )
    monkeypatch.setattr(
        archive_model, "vehicle_has_in_transit_batch", lambda vid: False
    )
    monkeypatch.setattr(
        archive_model,
        "assign_vehicle",
        lambda vid: state["assigned"].append(vid) or 1,
    )
    monkeypatch.setattr(
        archive_model, "release_vehicle", lambda vid: state["released"].append(vid) or 1
    )
    monkeypatch.setattr(
        "model.transport_model.insert_route",
        lambda data: state["routes"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.transport_model.get_latest_route_by_batch",
        lambda no: {"id": 3},
    )
    monkeypatch.setattr(
        batch_model,
        "dispatch_with_route",
        lambda bid, status, transfer: state["transfers"].append((bid, status, transfer))
        or True,
    )
    monkeypatch.setattr(
        dispatch_service,
        "write_log",
        lambda *a, **k: state["logs"].append(a),
    )

    def fake_describe(batch_no):
        if state["profile_error"]:
            raise state["profile_error"]
        return state["profile"]

    monkeypatch.setattr(
        "service.threshold_service.describe_batch_thresholds", fake_describe
    )
    return state


# ---------------- DTO ----------------


def test_dispatch_dto_plate_no_accepted():
    """提供车牌号时不要求 vehicle_id，且保留路线必填项。"""
    dto = DispatchDTO.from_dict(_DISPATCH_PLATE)
    assert dto.values["plate_no"] == "沪B·D8866"
    assert dto.values["vehicle_id"] is None


def test_dispatch_dto_legacy_vehicle_id_still_valid():
    """旧调用仍可仅传 vehicle_id（不传 plate_no），行为不变。"""
    dto = DispatchDTO.from_dict(
        {
            "vehicle_id": 7,
            "origin": "上海",
            "destination": "杭州",
        }
    )
    assert dto.values["vehicle_id"] == 7
    assert dto.values["plate_no"] is None


def test_dispatch_dto_invalid_vehicle_id_still_rejected():
    """旧 vehicle_id 非法仍按既有口径 1001（回归保护）。"""
    with pytest.raises(BusinessError) as exc:
        DispatchDTO.from_dict({"vehicle_id": 0, "origin": "上海", "destination": "杭州"})
    assert exc.value.code == 1001


def test_dispatch_dto_plate_and_vehicle_missing_rejected():
    """车牌号与车辆 ID 均缺失 → 1001。"""
    with pytest.raises(BusinessError) as exc:
        DispatchDTO.from_dict({"origin": "上海", "destination": "杭州"})
    assert exc.value.code == 1001


@pytest.mark.parametrize(
    "raw,key,expected",
    [
        ({"batch_id": 3}, "batch_id", 3),
        ({"temp_lower": 0, "temp_upper": 8}, "temp_lower", 0.0),
        ({"temp_upper": 8, "humidity_upper": 85}, "temp_upper", 8.0),
        ({"humidity_lower": 75}, "humidity_lower", 75.0),
        ({}, "batch_id", None),
    ],
)
def test_vehicle_filter_dto(raw, key, expected):
    """温湿度区间筛选参数 DTO 归一化与可空处理。"""
    assert VehicleFilterDTO.from_dict(raw).values[key] == expected


# ---------------- service：区间包含匹配 ----------------


def test_available_vehicles_no_filters_returns_all(_stub):
    """无筛选参数时返回全部本企业空闲车辆（兼容既有行为）。"""
    assert dispatch_service.available_vehicles() == _VEHICLES


def test_available_vehicles_by_batch_range(_stub):
    """按批次生效区间筛选：车辆运行带 [L车,H车] 完全落在货物要求区间内才算适合。
    车7 温度[6,8] 湿度[80,85] ⊆ 批次[5,10]/[78,88] → 适合；
    车8 温度[12,15] 超出 10 → 不适合。
    """
    result = dispatch_service.available_vehicles({"batch_id": 1})
    assert [v["plate_no"] for v in result] == ["沪B·D8866"]


def test_available_vehicles_manual_range_overrides_batch(_stub):
    """手动要求区间优先于批次生效区间，放宽后两辆车运行带均落入。"""
    result = dispatch_service.available_vehicles(
        {
            "batch_id": 1,
            "temp_lower": 5,
            "temp_upper": 16,
            "humidity_lower": 78,
            "humidity_upper": 92,
        }
    )
    assert [v["plate_no"] for v in result] == ["沪B·D8866", "沪B·E9999"]


def test_available_vehicles_manual_only_upper(_stub):
    """仅手动指定要求上限时，下界不约束；湿度维度不筛选。"""
    result = dispatch_service.available_vehicles({"temp_upper": 10})
    assert [v["plate_no"] for v in result] == ["沪B·D8866"]


def test_available_vehicles_too_cold_excluded(_stub):
    """过冷的车辆运行带低于要求下界时被排除（不过冷也不过热）。"""
    result = dispatch_service.available_vehicles(
        {"temp_lower": 0, "temp_upper": 4, "humidity_lower": 75, "humidity_upper": 90}
    )
    # 车7 [6,8] 过热、车8 [12,15] 过热 → 均不适合
    assert result == []


def test_available_vehicles_batch_profile_missing_degrades(_stub):
    """批次三级阈值均缺失（3003）时降级为不筛选，不阻断出库。"""
    _stub["profile_error"] = ThresholdConfigError()
    assert dispatch_service.available_vehicles({"batch_id": 1}) == _VEHICLES


def test_vehicle_fits_strict_boundary():
    """边界：车辆运行带恰好等于要求区间视为适合，越界（过冷/过热）不适合。"""
    assert dispatch_service._vehicle_fits(
        {
            "hysteresis_lower": 6.0,
            "alarm_upper": 8.0,
            "humidity_lower": 80.0,
            "humidity_upper": 85.0,
        },
        5.0,
        10.0,
        78.0,
        88.0,
    )
    # 过热
    assert not dispatch_service._vehicle_fits(
        {
            "hysteresis_lower": 6.0,
            "alarm_upper": 10.01,
            "humidity_lower": 80.0,
            "humidity_upper": 85.0,
        },
        5.0,
        10.0,
        78.0,
        88.0,
    )
    # 过冷
    assert not dispatch_service._vehicle_fits(
        {
            "hysteresis_lower": 4.99,
            "alarm_upper": 8.0,
            "humidity_lower": 80.0,
            "humidity_upper": 85.0,
        },
        5.0,
        10.0,
        78.0,
        88.0,
    )
    # 缺字段
    assert not dispatch_service._vehicle_fits(
        {"alarm_upper": 8.0}, 5.0, 10.0, 78.0, 88.0
    )


# ---------------- service：车牌号出库调度 ----------------


def test_dispatch_by_plate_ok(_stub):
    """车牌号绑定：解析成本企业空闲车辆主键，写入流转记录并占位。"""
    result = dispatch_service.dispatch_outbound(1, _DISPATCH_PLATE, "operator01")
    assert _stub["assigned"] == [7]
    assert _stub["transfers"][0][2]["vehicle_id"] == 7
    assert result["vehicle_id"] == 7


def test_dispatch_by_plate_not_in_enterprise(_stub):
    """车牌不属于本企业空闲车辆档案 → 3015，不占位。"""
    data = dict(_DISPATCH_PLATE, plate_no="京A·00000")
    with pytest.raises(VehicleOccupiedError) as exc:
        dispatch_service.dispatch_outbound(1, data, "operator01")
    assert exc.value.code == 3015
    assert _stub["assigned"] == []


def test_dispatch_by_legacy_vehicle_id_compatible(_stub):
    """兼容旧 vehicle_id 参数路径，既有调用不受影响。"""
    data = {
        "vehicle_id": 7,
        "origin": "上海冷库",
        "destination": "杭州仓",
    }
    result = dispatch_service.dispatch_outbound(1, data, "operator01")
    assert result["vehicle_id"] == 7
    assert _stub["assigned"] == [7]


# ---------------- bp：接口参数与权限 ----------------


def _client(monkeypatch, role):
    app = Flask(__name__)
    from route import dispatch_bp

    app.register_blueprint(dispatch_bp.dispatch_bp)

    @app.errorhandler(BusinessError)
    def _handle(error):
        return jsonify(error.to_response()), error.http_status

    @app.errorhandler(404)
    def _404(_e):
        return jsonify(fail(1004, "请求路径或方法不存在")), 404

    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, allow_roles: (
            (_ for _ in ()).throw(ForbiddenError())
            if role not in allow_roles
            else {"username": "u1", "role": role}
        ),
    )
    return app.test_client()


@pytest.mark.parametrize("role", [ROLE_OPERATOR, ROLE_ADMIN, ROLE_INSPECTOR])
def test_available_endpoint_passes_filter_params(monkeypatch, role):
    """筛选查询参数透传给 service，全部已登录角色只读。"""
    seen = {}
    monkeypatch.setattr(
        dispatch_service,
        "available_vehicles",
        lambda filters=None: seen.update({"filters": filters}) or [],
    )
    resp = _client(monkeypatch, role).get(
        "/api/vehicles/available?batch_id=1&temp_lower=0&temp_upper=8&humidity_lower=75&humidity_upper=90",
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 200
    assert seen["filters"] == {
        "batch_id": "1",
        "temp_lower": "0",
        "temp_upper": "8",
        "humidity_lower": "75",
        "humidity_upper": "90",
    }


def test_dispatch_endpoint_accepts_plate_no(monkeypatch):
    """POST /dispatch 接受 plate_no 并透传给 service。"""
    seen = {}
    monkeypatch.setattr(
        dispatch_service,
        "dispatch_outbound",
        lambda bid, data, op: seen.update({"data": data, "op": op}) or {"ok": True},
    )
    resp = _client(monkeypatch, ROLE_OPERATOR).post(
        "/api/batches/1/dispatch",
        json=_DISPATCH_PLATE,
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 200
    assert seen["data"]["plate_no"] == "沪B·D8866"


def test_dispatch_endpoint_denied_for_enterprise_admin(monkeypatch):
    """企业管理员不执行出库分配（403/1003）。"""
    monkeypatch.setattr(
        dispatch_service,
        "dispatch_outbound",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应调用")),
    )
    resp = _client(monkeypatch, ROLE_ENTERPRISE_ADMIN).post(
        "/api/batches/1/dispatch",
        json=_DISPATCH_PLATE,
        headers={"Authorization": "Bearer T"},
    )
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003
