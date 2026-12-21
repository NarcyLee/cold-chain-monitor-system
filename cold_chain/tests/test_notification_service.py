"""通知服务测试：告警推送、本人隔离、已读标记与未读计数。"""

import pytest

from common.exception import NotificationNotFoundError, ValidationError
from service import notification_service

_STATE = {
    "alarm": None,
    "users": [],
    "total": 0,
    "unread": 0,
    "affected": 0,
}
_CALLS = {"insert": [], "list": [], "total": [], "mark": [], "batch": []}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换数据访问层，测试不连接数据库。"""
    _STATE.update({"alarm": None, "users": [], "total": 0, "unread": 0, "affected": 0})
    for calls in _CALLS.values():
        calls.clear()

    monkeypatch.setattr(
        "model.alert_model.get_latest_alarm",
        lambda batch_no, alarm_type: _STATE["alarm"],
    )
    monkeypatch.setattr("model.user_model.list_enabled_users", lambda: _STATE["users"])
    monkeypatch.setattr(
        "model.notification_model.insert_notifications",
        lambda rows: _CALLS["insert"].append(rows) or len(rows),
    )
    monkeypatch.setattr(
        "model.notification_model.list_notifications",
        lambda user_id, filters, page, page_size: (
            _CALLS["list"].append((user_id, filters, page, page_size)) or []
        ),
    )
    monkeypatch.setattr(
        "model.notification_model.list_notifications_total",
        lambda user_id, filters: (
            _CALLS["total"].append((user_id, filters)) or _STATE["total"]
        ),
    )
    monkeypatch.setattr(
        "model.notification_model.count_unread", lambda user_id: _STATE["unread"]
    )
    monkeypatch.setattr(
        "model.notification_model.mark_read",
        lambda user_id, notification_id: (
            _CALLS["mark"].append((user_id, notification_id)) or _STATE["affected"]
        ),
    )
    monkeypatch.setattr(
        "model.notification_model.mark_read_batch",
        lambda user_id, ids: (
            _CALLS["batch"].append((user_id, ids)) or _STATE["affected"]
        ),
    )


def _alarm_record(alarm_type="temp", value=9.5, threshold=8.0):
    """构造滞环判定产出的告警快照。"""
    return {
        "batch_no": "B001",
        "alarm_type": alarm_type,
        "trigger_value": value,
        "threshold": threshold,
        "status": "pending",
    }


def _users(count=3):
    """构造启用账号列表。"""
    return [
        {"id": index + 1, "username": "user%d" % (index + 1), "role": "operator"}
        for index in range(count)
    ]


def test_push_creates_notification_per_enabled_user():
    """告警推送为每个启用账号生成一条未读通知，并带告警与批次信息。"""
    _STATE["alarm"] = {"id": 9}
    _STATE["users"] = _users(3)

    created = notification_service.push_alarm_notification(_alarm_record())

    assert created == 3
    rows = _CALLS["insert"][0]
    assert [row["user_id"] for row in rows] == [1, 2, 3]
    assert all(row["alarm_id"] == 9 for row in rows)
    assert all(row["batch_no"] == "B001" for row in rows)
    assert all(row["is_read"] == 0 for row in rows)
    assert rows[0]["title"] == "冷链告警：温度超限"
    assert "9.50℃" in rows[0]["content"]
    assert "8.00℃" in rows[0]["content"]


def test_push_humidity_uses_percent_unit():
    """湿度告警使用 %RH 单位与湿度标题。"""
    _STATE["alarm"] = {"id": 10}
    _STATE["users"] = _users(1)

    notification_service.push_alarm_notification(_alarm_record("humidity", 90.5, 85.0))

    row = _CALLS["insert"][0][0]
    assert row["title"] == "冷链告警：湿度超限"
    assert "90.50%RH" in row["content"]


def test_push_without_alarm_or_users():
    """查不到告警或无启用账号时不生成通知。"""
    _STATE["alarm"] = None
    _STATE["users"] = _users(1)
    assert notification_service.push_alarm_notification(_alarm_record()) == 0

    _STATE["alarm"] = {"id": 9}
    _STATE["users"] = []
    assert notification_service.push_alarm_notification(_alarm_record()) == 0
    assert _CALLS["insert"] == []


def test_unread_count_passthrough():
    """未读数量直接取当前用户统计结果。"""
    _STATE["unread"] = 5
    assert notification_service.unread_count(7) == 5


def test_list_passes_user_and_filter():
    """列表查询强制带当前用户与已读筛选。"""
    _STATE["total"] = 2

    notification_service.list_notifications({"is_read": "0"}, 2, 10, 7)
    total = notification_service.list_notifications_total({"is_read": "0"}, 7)

    assert _CALLS["list"] == [(7, {"is_read": 0}, 2, 10)]
    assert _CALLS["total"] == [(7, {"is_read": 0})]
    assert total == 2


def test_list_rejects_invalid_is_read():
    """非法已读筛选 → 1001，且不查询数据库。"""
    with pytest.raises(ValidationError):
        notification_service.list_notifications({"is_read": "9"}, 1, 10, 7)
    assert _CALLS["list"] == []


def test_mark_read_success():
    """单条已读成功返回新状态，并以 (user_id, id) 顺序限定归属。"""
    _STATE["affected"] = 1

    result = notification_service.mark_read(5, 7)

    assert result == {"id": 5, "is_read": 1}
    assert _CALLS["mark"] == [(7, 5)]


def test_mark_read_not_found_or_foreign():
    """不存在或不属于本人（受影响 0 行）→ 6001。"""
    _STATE["affected"] = 0

    with pytest.raises(NotificationNotFoundError) as exc:
        notification_service.mark_read(5, 7)
    assert exc.value.code == 6001


def test_mark_read_batch_deduplicated():
    """批量已读入参去重后下传，返回实际更新条数。"""
    _STATE["affected"] = 2

    result = notification_service.mark_read_batch({"ids": [1, 2, 2]}, 7)

    assert result == {"updated": 2}
    assert _CALLS["batch"] == [(7, [1, 2])]


def test_mark_read_batch_rejects_empty():
    """批量已读空列表 → 1001。"""
    with pytest.raises(ValidationError):
        notification_service.mark_read_batch({"ids": []}, 7)
    assert _CALLS["batch"] == []
