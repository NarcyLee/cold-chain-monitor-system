"""日志服务单元测试：时间范围校验与参数化检索。"""

import pytest

from common.exception import TimeRangeError
from model import log_model
from service import log_service

_CALLS = []


@pytest.fixture(autouse=True)
def stub_query(monkeypatch):
    """替换数据访问，记录 SQL 与参数，不连数据库。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append((sql, params))
        return []

    monkeypatch.setattr(log_model, "execute_query", fake_query)
    monkeypatch.setattr(log_model, "execute_update", lambda sql, params=(): 1)


def test_time_range_invalid():
    """起始晚于结束 → 4002。"""
    with pytest.raises(TimeRangeError) as exc:
        log_service.query_logs(
            {"start_time": "2026-12-02T00:00:00", "end_time": "2026-12-01T00:00:00"},
            1,
            20,
        )
    assert exc.value.code == 4002


def test_query_logs_builds_where_and_limit():
    """筛选条件拼入参数化 WHERE，分页参数正确。"""
    log_service.query_logs(
        {
            "operator": "admin",
            "operation_type": "login",
            "keyword": "x",
            "start_time": "2026-12-01T00:00:00",
            "end_time": "2026-12-02T00:00:00",
        },
        2,
        10,
    )
    sql, params = _CALLS[0]
    assert "WHERE" in sql
    assert "operator LIKE" in sql
    assert "created_at >=" in sql
    assert "LIMIT" in sql
    assert params[-2:] == (10, 10)
    assert "admin" in str(params)


def test_query_logs_no_filters():
    """无筛选时不生成 WHERE，分页从 0 偏移。"""
    log_service.query_logs({}, 1, 20)
    sql, params = _CALLS[0]
    assert "WHERE" not in sql
    assert params == (20, 0)


def test_query_logs_total():
    """总数查询走 COUNT，返回 0。"""
    assert log_service.query_logs_total({"operator": "admin"}) == 0
