"""批次流转流水线单元测试：车辆状态流转、出库调度校验、签收与溯源链路。

分层覆盖：
1. DTO：出库调度必填项校验；
2. model：空闲车辆查询、原子占位/释放、在运批次兜底校验、带 route_id 流转写入；
3. service：出库调度成功/无空闲车辆/车辆被占用/批次状态错误/异常补偿释放、
   签收成功/条件不满足/重复签收；
4. trace_service.pipeline：流水线聚合与批次不存在；
5. bp：角色白名单（操作员/管理员可写、质检员只读）与错误码映射。

全程 monkeypatch model / db 层，不连真实数据库；不改动任何既有测试。
"""

import pytest

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    ROUTE_STATUS_IN_PROGRESS,
    TRANSFER_OUTBOUND,
    VEHICLE_STATUS_IDLE,
    VEHICLE_STATUS_TRANSPORTING,
)
from common.exception import (
    BatchNotFoundError,
    BatchStatusError,
    NoIdleVehicleError,
    SignOffNotAllowedError,
    ValidationError,
    VehicleOccupiedError,
)
from dto.dispatch_dto import DispatchDTO
from model import archive_model, batch_model
from service import dispatch_service, trace_service

# 保存未打桩的原始函数引用，供 model 层 SQL 断言测试直接调用
_ORIG_ASSIGN_VEHICLE = archive_model.assign_vehicle
_ORIG_RELEASE_VEHICLE = archive_model.release_vehicle
_ORIG_DISPATCH_WITH_ROUTE = batch_model.dispatch_with_route

# ---------------- 公共桩状态 ----------------

_STATE = {}
_CALLS = {}


def _reset():
    _STATE.clear()
    _CALLS.clear()
    _STATE.update(
        {
            "batch": {"id": 1, "batch_no": "B1", "status": BATCH_STATUS_IN_STORAGE},
            "idle_vehicles": [{"id": 7, "plate_no": "沪A00001", "carrier": "顺丰"}],
            "idle_vehicle": {
                "id": 7,
                "plate_no": "沪A00001",
                "status": VEHICLE_STATUS_IDLE,
            },
            "active_in_transit": False,
            "assign_rows": 1,
            "route": {
                "id": 3,
                "batch_no": "B1",
                "origin": "A",
                "destination": "B",
                "status": ROUTE_STATUS_IN_PROGRESS,
            },
            "outbound": {
                "id": 11,
                "batch_no": "B1",
                "operation_type": TRANSFER_OUTBOUND,
                "vehicle_id": 7,
                "route_id": 3,
            },
            "transfers": [
                {
                    "operation_type": "inbound",
                    "location": "冷库A",
                    "created_at": "2026-12-01 09:00:00",
                },
                {
                    "operation_type": TRANSFER_OUTBOUND,
                    "vehicle_id": 7,
                    "route_id": 3,
                    "location": "B",
                    "created_at": "2026-12-01 10:00:00",
                },
            ],
            "routes": [
                {
                    "id": 3,
                    "batch_no": "B1",
                    "origin": "A",
                    "destination": "B",
                    "status": ROUTE_STATUS_IN_PROGRESS,
                    "waypoints": None,
                    "signed_at": None,
                    "signed_by": None,
                }
            ],
            "dispatch_raise": None,
        }
    )
    for key in (
        "assign",
        "release",
        "set_status",
        "insert_route",
        "dispatch_with_route",
        "complete_route",
        "logs",
        "idle_queries",
        "has_in_transit_queries",
    ):
        _CALLS[key] = []


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换 model 层与日志写入，隔离数据库。"""
    _reset()
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_id", lambda bid: _STATE["batch"]
    )
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no",
        lambda no: _STATE["batch"] if no == "B1" else None,
    )
    monkeypatch.setattr(
        "model.batch_model.list_transfers", lambda no: _STATE["transfers"]
    )
    monkeypatch.setattr(
        "model.batch_model.get_latest_outbound_transfer", lambda no: _STATE["outbound"]
    )
    monkeypatch.setattr(
        "model.batch_model.dispatch_with_route",
        lambda bid, status, transfer: _CALLS["dispatch_with_route"].append(
            (bid, status, transfer)
        )
        or True,
    )
    monkeypatch.setattr(
        "model.archive_model.list_idle_vehicles",
        lambda: _CALLS["idle_queries"].append(1) or _STATE["idle_vehicles"],
    )
    monkeypatch.setattr(
        "model.archive_model.get_idle_vehicle_by_id", lambda vid: _STATE["idle_vehicle"]
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_id", lambda vid: _STATE["idle_vehicle"]
    )
    monkeypatch.setattr(
        "model.archive_model.vehicle_has_in_transit_batch",
        lambda vid: _CALLS["has_in_transit_queries"].append(vid)
        or _STATE["active_in_transit"],
    )
    monkeypatch.setattr(
        "model.archive_model.assign_vehicle",
        lambda vid: _CALLS["assign"].append(vid) or _STATE["assign_rows"],
    )
    monkeypatch.setattr(
        "model.archive_model.release_vehicle",
        lambda vid: _CALLS["release"].append(vid) or 1,
    )
    monkeypatch.setattr(
        "model.archive_model.set_vehicle_status",
        lambda vid, status: _CALLS["set_status"].append((vid, status)) or 1,
    )
    monkeypatch.setattr(
        "model.transport_model.insert_route",
        lambda data: _CALLS["insert_route"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.transport_model.get_latest_route_by_batch", lambda no: _STATE["route"]
    )
    monkeypatch.setattr(
        "model.transport_model.get_route_by_id", lambda rid: _STATE["route"]
    )
    monkeypatch.setattr(
        "model.transport_model.list_routes_by_batch", lambda no: _STATE["routes"]
    )
    monkeypatch.setattr(
        "model.transport_model.complete_route",
        lambda rid, by: _CALLS["complete_route"].append((rid, by)) or 1,
    )
    monkeypatch.setattr(
        "service.dispatch_service.write_log",
        lambda *args, **kwargs: _CALLS["logs"].append(args),
    )


_DISPATCH_OK = {
    "vehicle_id": 7,
    "origin": "上海冷库",
    "destination": "杭州仓",
    "waypoints": "苏州",
    "location": "杭州仓",
}


# ---------------- DTO ----------------


def test_dispatch_dto_missing_origin():
    """缺起点 → 1001。"""
    data = dict(_DISPATCH_OK)
    data.pop("origin")
    with pytest.raises(ValidationError) as exc:
        DispatchDTO.from_dict(data)
    assert exc.value.code == 1001


def test_dispatch_dto_invalid_vehicle():
    """车辆编号非正整数 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        DispatchDTO.from_dict(dict(_DISPATCH_OK, vehicle_id=0))
    assert exc.value.code == 1001


# ---------------- model ----------------


def test_model_assign_and_release_vehicle(monkeypatch):
    """原子占位与释放 SQL 带状态条件，避免覆盖非预期状态。"""
    seen = []

    def fake_update(sql, params=()):
        seen.append((sql, params))
        return 1

    monkeypatch.setattr(archive_model, "execute_update", fake_update)
    assert _ORIG_ASSIGN_VEHICLE(7) == 1
    assert VEHICLE_STATUS_TRANSPORTING in seen[-1][1]
    assert VEHICLE_STATUS_IDLE in seen[-1][1]
    assert _ORIG_RELEASE_VEHICLE(7) == 1
    assert seen[-1][1][0] == VEHICLE_STATUS_IDLE


def test_model_dispatch_with_route_sql(monkeypatch):
    """带 route_id 的流转写入参数化且事务提交。"""
    seen = []

    def fake_transaction(operations):
        seen.extend(operations)
        return True

    monkeypatch.setattr(batch_model, "transaction", fake_transaction)
    transfer = {
        "batch_no": "B1",
        "operation_type": TRANSFER_OUTBOUND,
        "location": "B",
        "vehicle_id": 7,
        "operator": "op",
        "route_id": 3,
    }
    assert _ORIG_DISPATCH_WITH_ROUTE(1, BATCH_STATUS_IN_TRANSIT, transfer) is True
    assert any("route_id" in sql and "%s" in sql for sql, _ in seen)
    assert any(3 in params for _, params in seen)


# ---------------- service：出库调度 ----------------


def test_available_vehicles():
    """空闲车辆查询返回本企业 idle 列表。"""
    assert dispatch_service.available_vehicles() == _STATE["idle_vehicles"]


def test_dispatch_ok():
    """合法调度：占位车辆、写路线、写关联流转记录、记录日志。"""
    result = dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "operator01")
    assert _CALLS["assign"] == [7]
    assert _CALLS["release"] == []
    assert len(_CALLS["insert_route"]) == 1
    assert _CALLS["insert_route"][0]["status"] == ROUTE_STATUS_IN_PROGRESS
    assert _CALLS["insert_route"][0]["created_by"] == "operator01"
    assert _CALLS["dispatch_with_route"][0][1] == BATCH_STATUS_IN_TRANSIT
    assert _CALLS["dispatch_with_route"][0][2]["vehicle_id"] == 7
    assert _CALLS["dispatch_with_route"][0][2]["route_id"] == 3
    assert result["route"]["id"] == 3
    assert len(_CALLS["logs"]) == 1


def test_dispatch_batch_not_found():
    """批次不存在 → 3005。"""
    _STATE["batch"] = None
    with pytest.raises(BatchNotFoundError) as exc:
        dispatch_service.dispatch_outbound(9, _DISPATCH_OK, "op")
    assert exc.value.code == 3005
    assert _CALLS["assign"] == []


def test_dispatch_status_error():
    """非在库批次（如已转运）不可再调度 → 3006。"""
    _STATE["batch"] = {"id": 1, "batch_no": "B1", "status": BATCH_STATUS_IN_TRANSIT}
    with pytest.raises(BatchStatusError) as exc:
        dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "op")
    assert exc.value.code == 3006
    assert _CALLS["assign"] == []


def test_dispatch_no_idle_vehicle():
    """本企业无空闲车辆 → 3014，禁止强行分配。"""
    _STATE["idle_vehicles"] = []
    with pytest.raises(NoIdleVehicleError) as exc:
        dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "op")
    assert exc.value.code == 3014
    assert _CALLS["assign"] == []


def test_dispatch_vehicle_not_idle():
    """所选车辆非空闲或不属于本企业 → 3015。"""
    with pytest.raises(VehicleOccupiedError) as exc:
        dispatch_service.dispatch_outbound(1, dict(_DISPATCH_OK, vehicle_id=99), "op")
    assert exc.value.code == 3015
    assert _CALLS["assign"] == []


def test_dispatch_vehicle_has_active_batch():
    """车辆已绑定在运批次 → 3015，同一车辆同一时间只能绑定一个在运批次。"""
    _STATE["active_in_transit"] = True
    with pytest.raises(VehicleOccupiedError) as exc:
        dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "op")
    assert exc.value.code == 3015
    assert _CALLS["assign"] == []


def test_dispatch_atomic_claim_conflict():
    """并发下原子占位失败 → 3015，不写路线与流转记录。"""
    _STATE["assign_rows"] = 0
    with pytest.raises(VehicleOccupiedError) as exc:
        dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "op")
    assert exc.value.code == 3015
    assert _CALLS["insert_route"] == []
    assert _CALLS["dispatch_with_route"] == []


def test_dispatch_exception_compensates_vehicle(monkeypatch):
    """后续写库异常时补偿释放车辆占位，避免永久占用。"""

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr("model.batch_model.dispatch_with_route", boom)
    with pytest.raises(RuntimeError, match="db down"):
        dispatch_service.dispatch_outbound(1, _DISPATCH_OK, "op")
    assert _CALLS["assign"] == [7]
    assert _CALLS["release"] == [7]


# ---------------- service：签收 ----------------


def test_sign_off_ok():
    """合法签收：释放车辆、完成路线、写日志，不改变批次状态。"""
    _STATE["batch"] = {"id": 1, "batch_no": "B1", "status": BATCH_STATUS_IN_TRANSIT}
    result = dispatch_service.sign_off(1, {}, "operator01")
    assert _CALLS["release"] == [7]
    assert _CALLS["complete_route"] == [(3, "operator01")]
    assert result["status"] == "completed"
    assert len(_CALLS["logs"]) == 1


def test_sign_off_batch_not_in_transit():
    """非转运中批次签收 → 3016。"""
    _STATE["batch"] = {"id": 1, "batch_no": "B1", "status": BATCH_STATUS_IN_STORAGE}
    with pytest.raises(SignOffNotAllowedError) as exc:
        dispatch_service.sign_off(1, {}, "op")
    assert exc.value.code == 3016
    assert _CALLS["release"] == []


def test_sign_off_no_outbound_binding():
    """无在运车辆绑定 → 3016。"""
    _STATE["outbound"] = None
    with pytest.raises(SignOffNotAllowedError) as exc:
        dispatch_service.sign_off(1, {}, "op")
    assert exc.value.code == 3016


def test_sign_off_duplicate_rejected():
    """路线已 completed（重复签收）→ 3016。"""
    _STATE["route"] = dict(_STATE["route"], status="completed")
    with pytest.raises(SignOffNotAllowedError) as exc:
        dispatch_service.sign_off(1, {}, "op")
    assert exc.value.code == 3016
    assert _CALLS["release"] == []


# ---------------- trace_service.pipeline ----------------


def test_pipeline_aggregates_chain():
    """流水线聚合批次/入库/出库/车辆/路线，且不动 trace_batch 结构。"""
    result = trace_service.pipeline("B1")
    assert result["batch"]["batch_no"] == "B1"
    assert result["inbound"]["operation_type"] == "inbound"
    assert result["outbound"]["vehicle_id"] == 7
    assert result["vehicle"]["plate_no"] == "沪A00001"
    assert result["routes"][0]["origin"] == "A"


def test_pipeline_batch_not_found():
    """批次不存在 → 5004。"""
    from common.exception import TraceBatchNotFoundError

    with pytest.raises(TraceBatchNotFoundError) as exc:
        trace_service.pipeline("NOT_EXIST")
    assert exc.value.code == 5004


# ---------------- bp：权限与错误码 ----------------


def _client_and_allow(monkeypatch, role=None, code=None):
    """构造 Flask 测试客户端，桩化鉴权、app 工厂与 service。"""
    from route import dispatch_bp

    seen = []

    def fake_check_permission(token, allow_roles, allow_must_change=False):
        seen.append(list(allow_roles))
        if code is not None:
            raise code
        return {"username": "u1", "role": role}

    monkeypatch.setattr(
        dispatch_bp.auth_service, "check_permission", fake_check_permission
    )
    from app import create_app

    monkeypatch.setattr("app.load_config", lambda: None)
    monkeypatch.setattr("app.validate_config", lambda: None)
    monkeypatch.setattr("app.init_gateway", lambda app: None)
    monkeypatch.setattr("app.init_metrics", lambda app: None)
    monkeypatch.setattr("app.init_structured_logging", lambda app: None)
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client(), seen


def test_bp_dispatch_allows_operator_and_admin(monkeypatch):
    """出库调度白名单含操作员与管理员，质检员被拒。"""
    from common.exception import ForbiddenError

    monkeypatch.setattr(
        "service.dispatch_service.dispatch_outbound", lambda *a, **k: {"ok": True}
    )
    client, seen = _client_and_allow(monkeypatch, role=ROLE_OPERATOR)
    assert client.post("/api/batches/1/dispatch", json=_DISPATCH_OK).status_code == 200
    assert seen[-1] == [ROLE_OPERATOR, ROLE_ADMIN]

    client_deny, _ = _client_and_allow(monkeypatch, code=ForbiddenError())
    resp = client_deny.post("/api/batches/1/dispatch", json=_DISPATCH_OK)
    assert resp.status_code == 403
    assert resp.get_json()["code"] == 1003


def test_bp_sign_allows_operator_and_admin(monkeypatch):
    """签收白名单含操作员与管理员，质检员被拒。"""
    from common.exception import ForbiddenError

    monkeypatch.setattr(
        "service.dispatch_service.sign_off", lambda *a, **k: {"status": "completed"}
    )
    client, seen = _client_and_allow(monkeypatch, role=ROLE_ADMIN)
    assert client.post("/api/batches/1/sign", json={}).status_code == 200
    assert seen[-1] == [ROLE_OPERATOR, ROLE_ADMIN]

    client_deny, _ = _client_and_allow(monkeypatch, code=ForbiddenError())
    assert client_deny.post("/api/batches/1/sign", json={}).get_json()["code"] == 1003


def test_bp_available_and_pipeline_readonly(monkeypatch):
    """空闲车辆与流水线查询对三角色只读开放。"""
    monkeypatch.setattr(
        "service.dispatch_service.available_vehicles", lambda: [{"id": 7}]
    )
    monkeypatch.setattr("service.trace_service.pipeline", lambda no: {"batch_no": no})
    client, seen = _client_and_allow(monkeypatch, role=ROLE_INSPECTOR)
    assert client.get("/api/vehicles/available").status_code == 200
    assert set(seen[-1]) == {ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR}
    assert client.get("/api/trace/B1/pipeline").status_code == 200


def test_bp_error_codes_mapped(monkeypatch):
    """业务异常按统一映射表返回 HTTP 状态码。"""
    monkeypatch.setattr(
        "service.dispatch_service.dispatch_outbound", _raise(NoIdleVehicleError())
    )
    client, _ = _client_and_allow(monkeypatch, role=ROLE_OPERATOR)
    resp = client.post("/api/batches/1/dispatch", json=_DISPATCH_OK)
    assert resp.status_code == 409
    assert resp.get_json()["code"] == 3014

    monkeypatch.setattr(
        "service.dispatch_service.sign_off", _raise(SignOffNotAllowedError())
    )
    resp = client.post("/api/batches/1/sign", json={})
    assert resp.status_code == 422
    assert resp.get_json()["code"] == 3016


def _raise(exc):
    def inner(*args, **kwargs):
        raise exc

    return inner
