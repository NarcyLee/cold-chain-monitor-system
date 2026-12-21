"""告警 DAO 单元测试：筛选分页、原子确认、未处理告警判定。"""

import pytest

from model import alert_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据访问函数，记录 SQL 与参数。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        if "COUNT(*)" in sql:
            return [{"total": 5}]
        return [{"id": 1, "status": "pending"}]

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    monkeypatch.setattr(alert_model, "execute_query", fake_query)
    monkeypatch.setattr(alert_model, "execute_update", fake_update)


def test_list_alarms_filters():
    """状态、批次、类型筛选拼入参数化 WHERE，按触发时间倒序分页。"""
    alert_model.list_alarms(
        {"status": "pending", "batch_no": "B1", "alarm_type": "temp"}, 3, 10
    )
    _kind, sql, params = _CALLS[-1]
    assert "status = %s" in sql
    assert "batch_no = %s" in sql
    assert "alarm_type = %s" in sql
    assert "ORDER BY triggered_at DESC" in sql
    assert params[-2:] == (10, 20)


def test_list_alarms_total():
    """计数查询复用筛选条件。"""
    alert_model.list_alarms_total({"status": "pending"})
    _kind, sql, params = _CALLS[-1]
    assert "COUNT(*)" in sql
    assert params == ("pending",)


def test_confirm_alarm_atomic_where():
    """确认告警必须带 status 条件，保证并发原子性。"""
    affected = alert_model.confirm_alarm(5, "op")
    _kind, sql, params = _CALLS[-1]
    assert affected == 1
    assert "WHERE id = %s AND status = %s" in sql
    assert params == ("confirmed", "op", 5, "pending")


def test_has_pending_alarm():
    """未处理告警查询限定 status=pending。"""
    assert alert_model.has_pending_alarm("B1") is True
    _kind, sql, params = _CALLS[-1]
    assert "status = %s" in sql
    assert params == ("B1", "pending")


def test_insert_alarm_snapshot():
    """告警落库写入触发值/阈值快照。"""
    alert_model.insert_alarm(
        {
            "batch_no": "B1",
            "alarm_type": "temp",
            "trigger_value": 9.5,
            "threshold": 8.0,
            "status": "pending",
        }
    )
    _kind, sql, params = _CALLS[-1]
    assert "INSERT INTO t_alarm" in sql
    assert params == ("B1", "temp", 9.5, 8.0, "pending")
