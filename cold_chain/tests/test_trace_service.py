"""溯源服务单元测试：五类数据聚合、批次不存在与缺失数据空结果。"""

import pytest

from common.exception import TraceBatchNotFoundError
from service import trace_service

_DATA = {}


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换五类数据访问，不连数据库。"""
    _DATA.clear()
    _DATA.update(
        {
            "batch": None,
            "transfers": [],
            "env": [],
            "alarms": [],
            "quality": [],
            "equipment": [],
        }
    )
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: _DATA["batch"])
    monkeypatch.setattr(
        "model.batch_model.list_transfers", lambda no: _DATA["transfers"]
    )
    monkeypatch.setattr(
        "model.temp_model.query_env_data", lambda *args, **kwargs: _DATA["env"]
    )
    monkeypatch.setattr(
        "model.alert_model.list_alarms", lambda *args, **kwargs: _DATA["alarms"]
    )
    monkeypatch.setattr(
        "model.quality_model.list_quality_checks",
        lambda *args, **kwargs: _DATA["quality"],
    )
    monkeypatch.setattr(
        "model.equipment_model.list_by_batch", lambda no: _DATA["equipment"]
    )


def test_trace_batch_aggregates_five_sources():
    """五类数据按 batch_no 聚合成单一结果。"""
    _DATA["batch"] = {"batch_no": "B1"}
    _DATA["transfers"] = [{"operation_type": "inbound"}]
    _DATA["env"] = [{"temperature": 7.5}]
    _DATA["alarms"] = [{"alarm_type": "temp"}]
    _DATA["quality"] = [{"result": "pass"}]

    result = trace_service.trace_batch("B1")

    assert set(result.keys()) == {
        "batch",
        "transfers",
        "env_data",
        "alarms",
        "quality_checks",
        "equipment",
    }
    assert len(result["transfers"]) == 1
    assert len(result["env_data"]) == 1
    assert len(result["alarms"]) == 1
    assert len(result["quality_checks"]) == 1


def test_trace_batch_not_found():
    """批次编号不存在 → 5004。"""
    with pytest.raises(TraceBatchNotFoundError) as exc:
        trace_service.trace_batch("X")
    assert exc.value.code == 5004


def test_trace_batch_missing_data_empty():
    """批次存在但某类数据缺失 → 对应字段为空数组。"""
    _DATA["batch"] = {"batch_no": "B1"}
    result = trace_service.trace_batch("B1")
    assert result["transfers"] == []
    assert result["env_data"] == []
    assert result["alarms"] == []
    assert result["quality_checks"] == []
    assert result["equipment"] == []
