"""并发与幂等场景单元测试：告警原子确认、重复上报、状态顺序与不存在。"""

import pytest

from common.exception import (
    AlarmAlreadyConfirmedError,
    BatchNotFoundError,
    BatchStatusError,
)
from model import temp_model
from service import batch_service, monitor_service


def test_alarm_confirm_concurrency(monkeypatch):
    """并发确认：第二次受影响行数为 0 → 4004，状态不变。"""
    calls = []

    def fake_confirm(alarm_id, operator):
        calls.append(alarm_id)
        return 1 if len(calls) == 1 else 0

    monkeypatch.setattr("model.alert_model.confirm_alarm", fake_confirm)
    monkeypatch.setattr(
        "model.alert_model.get_alarm_by_id",
        lambda alarm_id: {"id": alarm_id, "status": "confirmed"},
    )
    monkeypatch.setattr(monitor_service, "write_log", lambda *args, **kwargs: None)

    assert monitor_service.confirm_alarm(5, "op")["status"] == "confirmed"
    with pytest.raises(AlarmAlreadyConfirmedError) as exc:
        monitor_service.confirm_alarm(5, "op")
    assert exc.value.code == 4004
    assert len(calls) == 2


def test_env_data_insert_idempotent(monkeypatch):
    """重复 (batch_no, recorded_at) 被唯一索引忽略，只计实际写入条数。"""
    affected = [1, 0]

    def fake_update(sql, params=()):
        return affected.pop(0) if affected else 0

    monkeypatch.setattr(temp_model, "execute_update", fake_update)
    records = [
        {
            "batch_no": "B1",
            "temperature": 7.5,
            "humidity": 82.0,
            "recorded_at": "2026-12-01T10:00:00",
            "source": "simulate",
        },
        {
            "batch_no": "B1",
            "temperature": 7.6,
            "humidity": 83.0,
            "recorded_at": "2026-12-01T10:00:00",
            "source": "simulate",
        },
    ]
    assert temp_model.insert_env_records(records) == 1


def test_batch_status_skip_transition(monkeypatch):
    """新建批次直接出库 → 3006，不写流转记录。"""
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_id",
        lambda batch_id: {"batch_no": "B1", "status": "new"},
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_id", lambda vehicle_id: {"id": vehicle_id}
    )
    monkeypatch.setattr(batch_service, "write_log", lambda *args, **kwargs: None)

    with pytest.raises(BatchStatusError) as exc:
        batch_service.outbound(1, 3, "上海", "op")
    assert exc.value.code == 3006


def test_inbound_batch_not_found(monkeypatch):
    """入库时批次不存在 → 3005。"""
    monkeypatch.setattr("model.batch_model.get_batch_by_id", lambda batch_id: None)
    with pytest.raises(BatchNotFoundError) as exc:
        batch_service.inbound(99, "冷库A", "op")
    assert exc.value.code == 3005


def test_outbound_vehicle_not_found(monkeypatch):
    """出库绑定车辆不存在 → 3007。"""
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_id",
        lambda batch_id: {"batch_no": "B1", "status": "in_storage"},
    )
    monkeypatch.setattr(
        "model.archive_model.get_vehicle_by_id", lambda vehicle_id: None
    )
    with pytest.raises(Exception) as exc:
        batch_service.outbound(1, 99, "上海", "op")
    assert exc.value.code == 3007
