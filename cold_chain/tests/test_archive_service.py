"""档案服务单元测试：冷库/车辆新增的阈值校验与编号判重。

全程 monkeypatch model 层与日志写入，不连数据库。断言按异常 code 与写入
调用校验，覆盖阈值非法、编号重复与成功三类分支。
"""

import pytest

from common.exception import (
    ColdStorageExistsError,
    ThresholdConfigError,
    ValidationError,
    VehicleExistsError,
)
from service import archive_service

_CALLS = {"cold": [], "vehicle": []}
_STATE = {"cold": None, "vehicle": None}

_COLD_OK = {
    "code": "CS001",
    "name": "冷库1",
    "category": "生鲜",
    "alarm_upper": 8,
    "hysteresis_lower": 6,
    "humidity_upper": 85,
    "humidity_lower": 80,
}

_VEHICLE_OK = {
    "plate_no": "沪A00001",
    "carrier": "顺丰",
    "vehicle_type": "冷藏车",
    "alarm_upper": 8,
    "hysteresis_lower": 6,
    "humidity_upper": 85,
    "humidity_lower": 80,
}


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换档案数据访问与日志写入，隔离数据库。"""
    _CALLS["cold"].clear()
    _CALLS["vehicle"].clear()
    _STATE["cold"] = None
    _STATE["vehicle"] = None

    monkeypatch.setattr(
        "model.archive_model.get_cold_storage_by_code", lambda code: _STATE["cold"]
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_plate", lambda plate: _STATE["vehicle"]
    )
    monkeypatch.setattr(
        "model.archive_model.insert_cold_storage",
        lambda data: _CALLS["cold"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.archive_model.insert_vehicle",
        lambda data: _CALLS["vehicle"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.archive_model.update_cold_storage", lambda aid, fields: 1
    )
    monkeypatch.setattr("model.archive_model.update_vehicle", lambda vid, fields: 1)
    monkeypatch.setattr(archive_service, "write_log", lambda *args, **kwargs: None)


def test_cold_storage_threshold_invalid():
    """温度阈值 L ≥ H → 3003。"""
    payload = dict(_COLD_OK, alarm_upper=6, hysteresis_lower=8)
    with pytest.raises(ThresholdConfigError) as exc:
        archive_service.create_cold_storage(payload, "admin")
    assert exc.value.code == 3003
    assert _CALLS["cold"] == []


def test_cold_storage_duplicate():
    """冷库编号重复 → 3001。"""
    _STATE["cold"] = {"id": 1, "code": "CS001"}
    with pytest.raises(ColdStorageExistsError) as exc:
        archive_service.create_cold_storage(_COLD_OK, "admin")
    assert exc.value.code == 3001
    assert _CALLS["cold"] == []


def test_cold_storage_ok():
    """合法冷库 → 写入一次，返回归一后的字段。"""
    result = archive_service.create_cold_storage(_COLD_OK, "admin")
    assert result["code"] == "CS001"
    assert result["alarm_upper"] == 8.0
    assert len(_CALLS["cold"]) == 1


def test_cold_storage_missing_threshold():
    """缺阈值字段 → DTO 抛 1001，不写库。"""
    payload = dict(_COLD_OK)
    payload.pop("alarm_upper")
    with pytest.raises(ValidationError) as exc:
        archive_service.create_cold_storage(payload, "admin")
    assert exc.value.code == 1001
    assert _CALLS["cold"] == []


def test_vehicle_duplicate():
    """车牌重复 → 3002。"""
    _STATE["vehicle"] = {"id": 1, "plate_no": "沪A00001"}
    with pytest.raises(VehicleExistsError) as exc:
        archive_service.create_vehicle(_VEHICLE_OK, "admin")
    assert exc.value.code == 3002
    assert _CALLS["vehicle"] == []


def test_vehicle_ok():
    """合法车辆 → 写入一次。"""
    archive_service.create_vehicle(_VEHICLE_OK, "admin")
    assert len(_CALLS["vehicle"]) == 1
    assert _CALLS["vehicle"][0]["plate_no"] == "沪A00001"


def test_update_cold_storage_threshold_invalid():
    """修改冷库提交非法阈值 → 3003。"""
    with pytest.raises(ThresholdConfigError):
        archive_service.update_cold_storage(
            1, {"alarm_upper": 5, "hysteresis_lower": 7}, "admin"
        )
