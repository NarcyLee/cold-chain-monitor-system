"""运输路线服务单元测试：批次状态校验、状态更新与不存在。"""

import pytest

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    ROUTE_STATUS_PLANNED,
)
from common.exception import (
    BatchNotFoundError,
    BatchStatusError,
    RouteStatusError,
    TransportRouteNotFoundError,
)
from service import transport_service

_STATE = {"batch": None, "route": None}
_CALLS = {"insert": [], "update": [], "logs": []}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换批次/路线数据访问与日志，不连数据库。"""
    _STATE["batch"] = None
    _STATE["route"] = None
    for key in _CALLS:
        _CALLS[key].clear()

    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: _STATE["batch"])
    monkeypatch.setattr(
        "model.transport_model.get_route_by_id", lambda rid: _STATE["route"]
    )
    monkeypatch.setattr(
        "model.transport_model.insert_route",
        lambda data: _CALLS["insert"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.transport_model.get_latest_route_by_batch",
        lambda no: {"id": 1, "batch_no": no, "status": ROUTE_STATUS_PLANNED},
    )
    monkeypatch.setattr(
        "model.transport_model.update_route_status",
        lambda rid, status: _CALLS["update"].append((rid, status)) or 1,
    )
    monkeypatch.setattr(
        transport_service,
        "write_log",
        lambda *args, **kwargs: _CALLS["logs"].append(args),
    )


def test_create_route_batch_not_found():
    """批次不存在 → 3005。"""
    with pytest.raises(BatchNotFoundError) as exc:
        transport_service.create_route(
            {"batch_no": "B1", "origin": "A", "destination": "B"}, "op"
        )
    assert exc.value.code == 3005
    assert _CALLS["insert"] == []


def test_create_route_batch_not_in_transit():
    """批次未处于转运中 → 3006。"""
    _STATE["batch"] = {"batch_no": "B1", "status": BATCH_STATUS_IN_STORAGE}
    with pytest.raises(BatchStatusError) as exc:
        transport_service.create_route(
            {"batch_no": "B1", "origin": "A", "destination": "B"}, "op"
        )
    assert exc.value.code == 3006
    assert _CALLS["insert"] == []


def test_create_route_ok():
    """转运中批次 → 初始状态 planned 并记录创建人。"""
    _STATE["batch"] = {"batch_no": "B1", "status": BATCH_STATUS_IN_TRANSIT}
    result = transport_service.create_route(
        {"batch_no": "B1", "origin": "A", "destination": "B"}, "op"
    )
    assert result["batch_no"] == "B1"
    assert _CALLS["insert"][0]["status"] == ROUTE_STATUS_PLANNED
    assert _CALLS["insert"][0]["created_by"] == "op"


def test_update_status_route_not_found():
    """路线不存在 → 3009。"""
    with pytest.raises(TransportRouteNotFoundError) as exc:
        transport_service.update_status(9, {"status": "in_progress"}, "op")
    assert exc.value.code == 3009


def test_update_status_invalid():
    """状态取值非法 → 3010。"""
    _STATE["route"] = {"id": 1}
    with pytest.raises(RouteStatusError) as exc:
        transport_service.update_status(1, {"status": "unknown"}, "op")
    assert exc.value.code == 3010


def test_update_status_ok():
    """合法状态更新写入。"""
    _STATE["route"] = {"id": 1}
    transport_service.update_status(1, {"status": "in_progress"}, "op")
    assert _CALLS["update"][0] == (1, "in_progress")


def test_get_route_not_found():
    """详情不存在 → 3009。"""
    with pytest.raises(TransportRouteNotFoundError):
        transport_service.get_route(9)
