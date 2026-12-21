"""温湿度服务单元测试：查询校验与实时看板聚合。"""

import pytest

from common.exception import BatchNotFoundError, TimeRangeError, ValidationError
from service import env_service

_DATA = {}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换数据访问与配置读取，不连数据库。"""
    _DATA.clear()
    _DATA.update({"recent": [], "latest": None, "batch": None, "rows": [], "total": 0})
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: _DATA["batch"])
    monkeypatch.setattr(
        "model.temp_model.query_env_data", lambda *args, **kwargs: _DATA["rows"]
    )
    monkeypatch.setattr(
        "model.temp_model.query_env_data_total", lambda *args, **kwargs: _DATA["total"]
    )
    monkeypatch.setattr(
        "model.temp_model.get_recent_env", lambda no, limit: _DATA["recent"]
    )
    monkeypatch.setattr("model.temp_model.get_latest_env", lambda no: _DATA["latest"])
    monkeypatch.setattr(
        env_service,
        "get_dashboard_config",
        lambda: {"series_limit": 3, "refresh_seconds": 3},
    )


def test_query_missing_batch():
    """缺批次编号 → 1001。"""
    with pytest.raises(ValidationError):
        env_service.query_env_data("", None, None, 1, 20)


def test_query_bad_time_range():
    """起始晚于结束 → 4002。"""
    with pytest.raises(TimeRangeError):
        env_service.query_env_data(
            "B1", "2026-12-02T00:00:00", "2026-12-01T00:00:00", 1, 20
        )


def test_query_batch_not_found():
    """批次不存在 → 3005。"""
    with pytest.raises(BatchNotFoundError) as exc:
        env_service.query_env_data("B1", None, None, 1, 20)
    assert exc.value.code == 3005


def test_query_ok():
    """合法查询返回列表与总数。"""
    _DATA["batch"] = {"batch_no": "B1"}
    _DATA["rows"] = [{"id": 1}]
    _DATA["total"] = 1
    result = env_service.query_env_data("B1", None, None, 2, 10)
    assert result["list"] == [{"id": 1}]
    assert result["total"] == 1


def test_dashboard_realtime():
    """实时看板：序列升序、统计值正确、最新值来自独立查询。"""
    _DATA["recent"] = [
        {"recorded_at": "2026-12-01T10:30:00", "temperature": 7.5, "humidity": 82.0},
        {"recorded_at": "2026-12-01T10:20:00", "temperature": 7.2, "humidity": 81.5},
        {"recorded_at": "2026-12-01T10:10:00", "temperature": 9.2, "humidity": 78.0},
    ]
    _DATA["latest"] = _DATA["recent"][0]

    result = env_service.dashboard_realtime("B1")

    assert len(result["series"]) == 3
    assert result["series"][0]["time"] == "2026-12-01T10:10:00"
    assert result["statistics"]["temperature_max"] == 9.2
    assert result["statistics"]["humidity_min"] == 78.0
    assert result["latest"]["temperature"] == 7.5
