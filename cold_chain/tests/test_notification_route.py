"""通知接口测试：角色放行、本人隔离、错误映射与批量已读。"""

import pytest
from flask import Flask

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.exception import BusinessError, NotificationNotFoundError
from route import notification_bp
from service import notification_service


@pytest.fixture
def client():
    """构造仅注册通知蓝图的轻量应用，并挂载统一业务异常处理。"""
    app = Flask(__name__)
    app.register_blueprint(notification_bp.notification_bp)

    @app.errorhandler(BusinessError)
    def handle_business_error(error):
        return error.to_response(), error.http_status

    return app.test_client()


def _login(monkeypatch, user_id=7, username="operator01"):
    """放行权限校验并记录允许角色，返回当前用户身份。"""
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"user_id": user_id, "username": username, "role": ROLE_OPERATOR}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


def test_unread_count_for_current_user(client, monkeypatch):
    """未读数接口返回本人未读数量，三种角色均可访问。"""
    calls = _login(monkeypatch)
    captured = {}

    def fake_count(user_id):
        captured["user_id"] = user_id
        return 4

    monkeypatch.setattr(notification_service, "unread_count", fake_count)

    response = client.get("/api/notifications/unread-count")

    assert response.status_code == 200
    assert response.get_json()["data"] == {"unread": 4}
    assert captured["user_id"] == 7
    assert calls == [[ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR]]


def test_list_notifications_scoped_to_user(client, monkeypatch):
    """列表分页透传筛选条件，并强制使用 token 中的用户。"""
    _login(monkeypatch)
    captured = {}

    def fake_list(filters, page, page_size, user_id):
        captured["list"] = (dict(filters), page, page_size, user_id)
        return [{"id": 1, "title": "冷链告警：温度超限"}]

    def fake_total(filters, user_id):
        captured["total"] = (dict(filters), user_id)
        return 1

    monkeypatch.setattr(notification_service, "list_notifications", fake_list)
    monkeypatch.setattr(notification_service, "list_notifications_total", fake_total)

    response = client.get("/api/notifications?is_read=0&page=2&page_size=10")

    data = response.get_json()["data"]
    assert response.status_code == 200
    assert data["total"] == 1
    assert data["page"] == 2
    assert captured["list"][0]["is_read"] == "0"
    assert captured["list"][3] == 7
    assert captured["total"][1] == 7


def test_mark_read_success(client, monkeypatch):
    """单条已读成功返回新状态。"""
    _login(monkeypatch)

    monkeypatch.setattr(
        notification_service,
        "mark_read",
        lambda notification_id, user_id: {
            "id": notification_id,
            "is_read": 1,
        },
    )

    response = client.put("/api/notifications/5/read")

    assert response.status_code == 200
    assert response.get_json()["data"] == {"id": 5, "is_read": 1}


def test_mark_read_not_found(client, monkeypatch):
    """不存在或他人通知 → 404 / 6001。"""
    _login(monkeypatch)

    def raise_not_found(notification_id, user_id):
        raise NotificationNotFoundError()

    monkeypatch.setattr(notification_service, "mark_read", raise_not_found)

    response = client.put("/api/notifications/99/read")

    assert response.status_code == 404
    assert response.get_json()["code"] == 6001


def test_mark_read_batch(client, monkeypatch):
    """批量已读透传 ids 与当前用户，返回更新条数。"""
    _login(monkeypatch)
    captured = {}

    def fake_batch(data, user_id):
        captured["data"] = data
        captured["user_id"] = user_id
        return {"updated": 2}

    monkeypatch.setattr(notification_service, "mark_read_batch", fake_batch)

    response = client.put("/api/notifications/read", json={"ids": [1, 2]})

    assert response.status_code == 200
    assert response.get_json()["data"] == {"updated": 2}
    assert captured == {"data": {"ids": [1, 2]}, "user_id": 7}
