"""温湿度 DAO 单元测试：时间段分页、幂等写入、最新/最近查询。"""

import pytest

from model import temp_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据访问函数，记录 SQL 与参数。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        if "COUNT(*)" in sql:
            return [{"total": 5}]
        return [{"id": 1, "temperature": 7.5}]

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    monkeypatch.setattr(temp_model, "execute_query", fake_query)
    monkeypatch.setattr(temp_model, "execute_update", fake_update)


def test_query_env_data_time_range():
    """批次 + 时间段筛选 + 分页参数化。"""
    temp_model.query_env_data("B1", "2026-12-01T00:00:00", "2026-12-02T00:00:00", 2, 10)
    _kind, sql, params = _CALLS[-1]
    assert "batch_no = %s" in sql
    assert "recorded_at >= %s" in sql
    assert "recorded_at <= %s" in sql
    assert "LIMIT %s OFFSET %s" in sql
    assert params[-2:] == (10, 10)


def test_query_env_data_total():
    """计数查询复用时间段条件。"""
    temp_model.query_env_data_total("B1", "2026-12-01T00:00:00", None)
    _kind, sql, params = _CALLS[-1]
    assert "COUNT(*)" in sql
    assert params == ("B1", "2026-12-01T00:00:00")


def test_insert_env_records_ignore_duplicate():
    """批量写入使用 INSERT IGNORE，重复键幂等忽略。"""
    records = [
        {
            "batch_no": "B1",
            "temperature": 7.5,
            "humidity": 82.0,
            "recorded_at": "2026-12-01T10:00:00",
            "source": "simulate",
        }
    ]
    assert temp_model.insert_env_records(records) == 1
    _kind, sql, params = _CALLS[-1]
    assert "INSERT IGNORE INTO t_env_data" in sql
    assert params == ("B1", 7.5, 82.0, "2026-12-01T10:00:00", "simulate")


def test_get_latest_env():
    """最新值查询按采集时间倒序取 1 条。"""
    temp_model.get_latest_env("B1")
    _kind, sql, params = _CALLS[-1]
    assert "ORDER BY recorded_at DESC LIMIT 1" in sql
    assert params == ("B1",)


def test_get_recent_env():
    """最近 N 条查询条数由配置传入。"""
    temp_model.get_recent_env("B1", 20)
    _kind, sql, params = _CALLS[-1]
    assert "LIMIT %s" in sql
    assert params == ("B1", 20)
