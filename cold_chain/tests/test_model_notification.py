"""通知 DAO 单元测试：写入、按接收人分页、未读统计与已读更新。"""

import pytest

from model import notification_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据访问函数，记录 SQL 与参数。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        if "COUNT(*)" in sql:
            return [{"total": 3}]
        return [{"id": 1, "is_read": 0}]

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    monkeypatch.setattr(notification_model, "execute_query", fake_query)
    monkeypatch.setattr(notification_model, "execute_update", fake_update)


def _row(user_id=2):
    """构造一条通知写入数据。"""
    return {
        "user_id": user_id,
        "username": "operator01",
        "alarm_id": 8,
        "batch_no": "B001",
        "title": "冷链告警：温度超限",
        "content": "批次 B001 温度超限",
        "is_read": 0,
    }


def test_insert_notifications_per_row():
    """逐行写入并返回条数，参数顺序与表字段一致。"""
    count = notification_model.insert_notifications([_row(1), _row(2)])

    assert count == 2
    kind, sql, params = _CALLS[-1]
    assert kind == "update"
    assert "INSERT INTO t_notification" in sql
    assert params == (2, "operator01", 8, "B001", "冷链告警：温度超限", "批次 B001 温度超限", 0)


def test_list_notifications_scoped_by_user_and_unread():
    """WHERE 强制带 user_id，is_read 可选；按未读优先、时间倒序分页。"""
    notification_model.list_notifications(7, {"is_read": 0}, 2, 10)

    kind, sql, params = _CALLS[-1]
    assert kind == "query"
    assert "user_id = %s" in sql
    assert "is_read = %s" in sql
    assert "ORDER BY is_read ASC, created_at DESC" in sql
    assert params == (7, 0, 10, 10)


def test_list_notifications_without_read_filter():
    """不传已读筛选时只按接收人过滤。"""
    notification_model.list_notifications(7, {"is_read": None}, 1, 20)

    _kind, sql, params = _CALLS[-1]
    assert "is_read = %s" not in sql
    assert params == (7, 20, 0)


def test_list_notifications_total():
    """计数查询复用接收人与筛选条件。"""
    total = notification_model.list_notifications_total(7, {"is_read": 1})

    assert total == 3
    _kind, sql, params = _CALLS[-1]
    assert "COUNT(*)" in sql
    assert params == (7, 1)


def test_count_unread():
    """未读统计固定 is_read = 0。"""
    assert notification_model.count_unread(7) == 3
    _kind, sql, params = _CALLS[-1]
    assert "user_id = %s AND is_read = 0" in sql
    assert params == (7,)


def test_mark_read_scoped_to_user():
    """单条已读同时限定 id、user_id 与未读状态，避免越权与重复更新。"""
    assert notification_model.mark_read(7, 5) == 1

    _kind, sql, params = _CALLS[-1]
    assert "WHERE id = %s AND user_id = %s AND is_read = 0" in sql
    assert params == (5, 7)


def test_mark_read_batch_placeholders():
    """批量已读按 id 数量生成占位符，参数为用户在前、id 在后。"""
    assert notification_model.mark_read_batch(7, [1, 2, 3]) == 1

    _kind, sql, params = _CALLS[-1]
    assert "id IN (%s, %s, %s)" in sql
    assert params == (7, 1, 2, 3)


def test_mark_read_batch_empty_skips_db():
    """空 id 列表直接返回 0，不执行 SQL。"""
    assert notification_model.mark_read_batch(7, []) == 0
    assert _CALLS == []
