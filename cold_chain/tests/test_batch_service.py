"""批次服务单元测试：新建判重、流转状态校验、出库车辆绑定。

全程 monkeypatch model 层与日志写入，不连数据库。断言按异常 code 与返回
结果校验，覆盖 create_batch / inbound / outbound 的成功与各类失败分支。
"""

import pytest

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
)
from common.exception import (
    BatchExistsError,
    BatchNotFoundError,
    BatchStatusError,
    ValidationError,
    VehicleBindingError,
)
from service import batch_service

# 可变状态容器：控制 model 层返回值，记录写入调用
_STATE = {"existing": None, "batch": None, "vehicle": None}
_CALLS = {"insert_batch": [], "transfer": []}


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换批次/车辆数据访问与日志写入，隔离数据库。"""
    _STATE.update({"existing": None, "batch": None, "vehicle": None})
    _CALLS["insert_batch"].clear()
    _CALLS["transfer"].clear()

    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no", lambda no: _STATE["existing"]
    )
    monkeypatch.setattr(
        "model.batch_model.insert_batch",
        lambda data: _CALLS["insert_batch"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_id", lambda bid: _STATE["batch"]
    )
    monkeypatch.setattr(
        "model.batch_model.transfer_with_status",
        lambda bid, status, transfer: _CALLS["transfer"].append((bid, status, transfer))
        or True,
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_id", lambda vid: _STATE["vehicle"]
    )
    monkeypatch.setattr(batch_service, "write_log", lambda *args, **kwargs: None)


def test_create_batch_duplicate_rejected():
    """编号已存在 → 3004，且不写库。"""
    _STATE["existing"] = {"id": 1, "batch_no": "B001"}
    with pytest.raises(BatchExistsError) as exc:
        batch_service.create_batch({"batch_no": "B001", "product_name": "苹果"}, "op")
    assert exc.value.code == 3004
    assert _CALLS["insert_batch"] == []


def test_create_batch_ok():
    """编号不重复 → 初始状态 new，写库一次。"""
    result = batch_service.create_batch(
        {"batch_no": "B001", "product_name": "苹果"}, "op"
    )
    assert result["batch_no"] == "B001"
    assert result["status"] == BATCH_STATUS_NEW
    assert len(_CALLS["insert_batch"]) == 1


def test_create_batch_missing_no():
    """缺批次编号 → DTO 抛 1001，不触达数据层。"""
    with pytest.raises(ValidationError) as exc:
        batch_service.create_batch({"product_name": "苹果"}, "op")
    assert exc.value.code == 1001
    assert _CALLS["insert_batch"] == []


def test_inbound_batch_not_found():
    """批次不存在 → 3005。"""
    with pytest.raises(BatchNotFoundError) as exc:
        batch_service.inbound(1, "冷库A", "op")
    assert exc.value.code == 3005


def test_inbound_status_error():
    """转运中批次不可再入库 → 3006。"""
    _STATE["batch"] = {"batch_no": "B001", "status": BATCH_STATUS_IN_TRANSIT}
    with pytest.raises(BatchStatusError) as exc:
        batch_service.inbound(1, "冷库A", "op")
    assert exc.value.code == 3006
    assert _CALLS["transfer"] == []


def test_inbound_ok():
    """新建批次入库 → 状态推进到 in_storage，写入一条流转记录。"""
    _STATE["batch"] = {"batch_no": "B001", "status": BATCH_STATUS_NEW}
    result = batch_service.inbound(1, "冷库A", "op")
    assert result["transfer"]["operation_type"] == "inbound"
    assert _CALLS["transfer"][0][1] == BATCH_STATUS_IN_STORAGE


def test_outbound_vehicle_missing():
    """绑定车辆不存在 → 3007，状态不变。"""
    _STATE["batch"] = {"batch_no": "B001", "status": BATCH_STATUS_IN_STORAGE}
    _STATE["vehicle"] = None
    with pytest.raises(VehicleBindingError) as exc:
        batch_service.outbound(1, 9, "上海", "op")
    assert exc.value.code == 3007
    assert _CALLS["transfer"] == []


def test_outbound_ok():
    """在库批次出库且车辆存在 → 状态推进到 in_transit。"""
    _STATE["batch"] = {"batch_no": "B001", "status": BATCH_STATUS_IN_STORAGE}
    _STATE["vehicle"] = {"id": 9, "plate_no": "沪A00001"}
    result = batch_service.outbound(1, 9, "上海", "op")
    assert result["transfer"]["operation_type"] == "outbound"
    assert result["transfer"]["vehicle_id"] == 9
    assert _CALLS["transfer"][0][1] == BATCH_STATUS_IN_TRANSIT


def test_outbound_missing_vehicle_id():
    """缺车辆编号 → DTO 抛 1001。"""
    _STATE["batch"] = {"batch_no": "B001", "status": BATCH_STATUS_IN_STORAGE}
    with pytest.raises(ValidationError) as exc:
        batch_service.outbound(1, None, "上海", "op")
    assert exc.value.code == 1001
