"""站内通知增强（FR-16）单元测试：model 聚合 → service 口径 → dto 校验 → route 接口。

分层覆盖：
1. model 层：增强列表 SQL 含新字段与分类/优先级筛选、user_id 强制隔离、
   一键已读写 read_at、分组统计参数化；
2. service 层：新字段推送赋值、增强查询透传、统计补零、一键已读；
3. dto 层：分类/优先级白名单、is_read 复用原口径；
4. route 层：接口 57～59 三角色放行/本人隔离/参数与响应结构。

全程 monkeypatch 数据访问层与权限校验，不连数据库、不签发 JWT；
原 t_notification 字段与原通知接口行为保持不变。
"""

import pytest
from flask import Flask, jsonify

from common.constants import (
    NOTIFY_CATEGORY_ALARM,
    NOTIFY_CATEGORY_QUALITY,
    NOTIFY_PRIORITY_HIGH,
    NOTIFY_PRIORITY_NORMAL,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import BusinessError, ValidationError
from dto.notification_enhanced_dto import NotificationEnhancedQueryDTO
from route import notification_bp
from service import notification_service

# -------------------- model 层 --------------------


def test_model_v2_columns_include_new_fields(monkeypatch):
    """增强列表 SELECT 含 category/priority/read_at。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.notification_model.execute_query", fake_execute)
    from model import notification_model

    notification_model.list_notifications_v2(7, {"is_read": 0}, 1, 20)
    for field in ("category", "priority", "read_at"):
        assert field in captured["sql"]
    assert "user_id = %s" in captured["sql"]
    assert 7 in captured["params"]


def test_model_v2_filters_category_and_priority(monkeypatch):
    """分类/优先级筛选以参数化条件进入 SQL，不拼接取值。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.notification_model.execute_query", fake_execute)
    from model import notification_model

    notification_model.list_notifications_v2(
        7, {"category": "alarm", "priority": "high"}, 1, 20
    )
    assert "category = %s" in captured["sql"]
    assert "priority = %s" in captured["sql"]
    assert "alarm" in captured["params"] and "high" in captured["params"]


def test_model_v2_user_id_always_enforced(monkeypatch):
    """即使筛选条件为空，user_id 仍强制进入 WHERE（防越权）。"""
    captured = {}

    def fake_execute(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return []

    monkeypatch.setattr("model.notification_model.execute_query", fake_execute)
    from model import notification_model

    notification_model.list_notifications_v2(99, {}, 1, 20)
    assert "user_id = %s" in captured["sql"]
    assert captured["params"][0] == 99


def test_model_mark_all_read_sets_read_at(monkeypatch):
    """一键已读同时写 is_read=1 与 read_at=NOW()，并限定本人未读。"""
    captured = {}

    def fake_update(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return 3

    monkeypatch.setattr("model.notification_model.execute_update", fake_update)
    from model import notification_model

    updated = notification_model.mark_all_read(7)
    assert updated == 3
    assert "read_at = NOW()" in captured["sql"]
    assert "is_read = 0" in captured["sql"]
    assert captured["params"] == (7,)


def test_model_group_count_parameterized(monkeypatch):
    """按分类/优先级统计均以 user_id 参数化分组。"""
    captured = []

    def fake_execute(sql, params=()):
        captured.append((sql, params))
        return [{"category": "alarm", "total": 2}]

    monkeypatch.setattr("model.notification_model.execute_query", fake_execute)
    from model import notification_model

    notification_model.count_by_category(7)
    notification_model.count_by_priority(7)
    for sql, params in captured:
        assert "GROUP BY" in sql
        assert params == (7,)


def test_model_insert_defaults_new_fields(monkeypatch):
    """row 携带新字段时，原 insert 自动分流到 v2 写入 category/priority。"""
    captured = {}

    def fake_update(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    monkeypatch.setattr("model.notification_model.execute_update", fake_update)
    from model import notification_model

    notification_model.insert_notifications(
        [
            {
                "user_id": 1,
                "username": "u",
                "alarm_id": 2,
                "batch_no": "B1",
                "title": "t",
                "content": "c",
                "is_read": 0,
                "category": "alarm",
                "priority": "high",
            }
        ]
    )
    assert "category" in captured["sql"] and "priority" in captured["sql"]
    assert captured["params"][-2:] == ("alarm", "high")


def test_model_insert_legacy_row_still_works(monkeypatch):
    """旧调用方（row 无新字段）仍走原 SQL，7 参数不变，行为完全兼容。"""
    captured = {}

    def fake_update(sql, params=()):
        captured["sql"] = sql
        captured["params"] = params
        return 1

    monkeypatch.setattr("model.notification_model.execute_update", fake_update)
    from model import notification_model

    notification_model.insert_notifications(
        [
            {
                "user_id": 1,
                "username": "u",
                "alarm_id": 2,
                "batch_no": "B1",
                "title": "t",
                "content": "c",
                "is_read": 0,
            }
        ]
    )
    assert "category" not in captured["sql"]
    assert len(captured["params"]) == 7


# -------------------- service 层 --------------------


def _stub_models(monkeypatch, **overrides):
    defaults = {
        "list_notifications_v2": lambda u, f, p, s: [],
        "list_notifications_v2_total": lambda u, f: 0,
        "count_unread": lambda u: 0,
        "count_by_category": lambda u: [],
        "count_by_priority": lambda u: [],
        "mark_all_read": lambda u: 0,
        "insert_notifications": lambda rows: len(rows),
        "get_latest_alarm": lambda b, t: None,
        "list_enabled_users": lambda: [],
    }
    defaults.update(overrides)
    for name, fn in defaults.items():
        module = (
            "model.notification_model"
            if name
            in (
                "list_notifications_v2",
                "list_notifications_v2_total",
                "count_unread",
                "count_by_category",
                "count_by_priority",
                "mark_all_read",
                "insert_notifications",
            )
            else "model."
            + ("alert_model" if name == "get_latest_alarm" else "user_model")
        )
        monkeypatch.setattr(module + "." + name, fn)


def test_service_stats_fills_zero(monkeypatch):
    """统计按全量分类/优先级补零，未读数来自 model。"""
    _stub_models(
        monkeypatch,
        count_unread=lambda u: 3,
        count_by_category=lambda u: [{"category": NOTIFY_CATEGORY_ALARM, "total": 2}],
        count_by_priority=lambda u: [{"priority": NOTIFY_PRIORITY_HIGH, "total": 1}],
    )
    result = notification_service.stats(7)
    assert result["unread"] == 3
    cat = {item["category"]: item["count"] for item in result["by_category"]}
    assert cat[NOTIFY_CATEGORY_ALARM] == 2
    assert cat[NOTIFY_CATEGORY_QUALITY] == 0
    pri = {item["priority"]: item["count"] for item in result["by_priority"]}
    assert pri[NOTIFY_PRIORITY_HIGH] == 1
    assert pri[NOTIFY_PRIORITY_NORMAL] == 0


def test_service_v2_query_passes_filters(monkeypatch):
    """增强查询把分类/优先级/已读筛选透传给 model。"""
    seen = {}

    def fake_list(u, f, p, s):
        seen.update({"user_id": u, "filters": f, "page": p, "page_size": s})
        return []

    _stub_models(monkeypatch, list_notifications_v2=fake_list)
    notification_service.list_notifications_v2(
        {"is_read": "0", "category": "alarm", "priority": "high"}, 2, 5, 7
    )
    assert seen["user_id"] == 7
    assert seen["filters"] == {"is_read": 0, "category": "alarm", "priority": "high"}
    assert seen["page"] == 2 and seen["page_size"] == 5


def test_service_mark_all_read(monkeypatch):
    """一键已读返回实际更新条数。"""
    _stub_models(monkeypatch, mark_all_read=lambda u: 5)
    assert notification_service.mark_all_read(7) == {"updated": 5}


def test_service_push_assigns_new_fields(monkeypatch):
    """告警推送给 category=alarm、priority=high。"""
    seen = {}

    def fake_insert(rows):
        seen["rows"] = rows
        return len(rows)

    _stub_models(
        monkeypatch,
        insert_notifications=fake_insert,
        get_latest_alarm=lambda b, t: {"id": 9},
        list_enabled_users=lambda: [{"id": 1, "username": "u1"}],
    )
    notification_service.push_alarm_notification(
        {
            "batch_no": "B1",
            "alarm_type": "temp",
            "trigger_value": 9.5,
            "threshold": 8.0,
        }
    )
    row = seen["rows"][0]
    assert row["category"] == NOTIFY_CATEGORY_ALARM
    assert row["priority"] == NOTIFY_PRIORITY_HIGH


# -------------------- dto 层 --------------------


def test_dto_category_whitelist():
    """分类须在白名单内，非法取值抛 1001。"""
    dto = NotificationEnhancedQueryDTO.from_dict({"category": "quality"})
    assert dto.category == NOTIFY_CATEGORY_QUALITY
    with pytest.raises(ValidationError):
        NotificationEnhancedQueryDTO.from_dict({"category": "not_exist"})


def test_dto_priority_whitelist():
    """优先级须在白名单内，非法取值抛 1001。"""
    dto = NotificationEnhancedQueryDTO.from_dict({"priority": "high"})
    assert dto.priority == NOTIFY_PRIORITY_HIGH
    with pytest.raises(ValidationError):
        NotificationEnhancedQueryDTO.from_dict({"priority": "urgent"})


def test_dto_is_read_reuses_base():
    """is_read 复用原口径：只允许 0/1。"""
    assert NotificationEnhancedQueryDTO.from_dict({"is_read": "0"}).is_read == 0
    with pytest.raises(ValidationError):
        NotificationEnhancedQueryDTO.from_dict({"is_read": "2"})


# -------------------- route 层 --------------------


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(notification_bp.notification_bp)

    @app.errorhandler(BusinessError)
    def handle(error):
        return jsonify(error.to_response()), error.http_status

    return app.test_client()


def _login(monkeypatch, user_id=7):
    calls = []

    def fake_check(token, allow_roles):
        calls.append(list(allow_roles))
        return {"user_id": user_id, "username": "u", "role": ROLE_OPERATOR}

    monkeypatch.setattr("service.auth_service.check_permission", fake_check)
    return calls


_HEADER = {"Authorization": "Bearer T"}


@pytest.mark.parametrize("role", [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR])
def test_v2_list_readonly_for_all_roles(client, monkeypatch, role):
    """增强列表对三角色只读开放。"""
    calls = _login(monkeypatch)
    monkeypatch.setattr(
        "service.auth_service.check_permission",
        lambda token, allow_roles: (
            calls.append(list(allow_roles))
            or {"user_id": 7, "username": "u", "role": role}
        ),
    )
    _stub_models(monkeypatch)
    resp = client.get("/api/notifications/v2", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["total"] == 0


def test_v2_list_filters_passed(client, monkeypatch):
    """增强列表把筛选参数透传，响应含新字段。"""
    _login(monkeypatch)
    seen = {}

    def fake_list(filters, page, page_size, user_id):
        seen.update({"filters": dict(filters), "user_id": user_id})
        return [{"id": 1, "category": "alarm", "priority": "high", "read_at": None}]

    monkeypatch.setattr("service.notification_service.list_notifications_v2", fake_list)
    monkeypatch.setattr(
        "service.notification_service.list_notifications_v2_total", lambda f, u: 1
    )
    resp = client.get(
        "/api/notifications/v2?is_read=0&category=alarm&priority=high", headers=_HEADER
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["list"][0]["priority"] == "high"
    assert seen["filters"]["category"] == "alarm"
    assert seen["user_id"] == 7


def test_v2_list_invalid_category_maps_400(client, monkeypatch):
    """非法分类 → 400 / 1001。"""
    _login(monkeypatch)
    _stub_models(monkeypatch)
    resp = client.get("/api/notifications/v2?category=bad", headers=_HEADER)
    assert resp.status_code == 400
    assert resp.get_json()["code"] == 1001


def test_stats_endpoint(client, monkeypatch):
    """统计接口返回 unread/by_category/by_priority，且 user_id 来自 token。"""
    _login(monkeypatch)
    seen = {}

    def fake_stats(user_id):
        seen["user_id"] = user_id
        return {"unread": 2, "by_category": [], "by_priority": []}

    monkeypatch.setattr("service.notification_service.stats", fake_stats)
    resp = client.get("/api/notifications/stats", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["unread"] == 2
    assert seen["user_id"] == 7


def test_stats_ignores_user_id_query(client, monkeypatch):
    """统计只认 token 的 user_id，忽略查询参数伪造。"""
    _login(monkeypatch, user_id=7)
    seen = {}

    def fake_stats(user_id):
        seen["user_id"] = user_id
        return {}

    monkeypatch.setattr("service.notification_service.stats", fake_stats)
    client.get("/api/notifications/stats?user_id=999", headers=_HEADER)
    assert seen["user_id"] == 7


def test_read_all_endpoint(client, monkeypatch):
    """一键已读接口返回实际更新条数，user_id 来自 token。"""
    _login(monkeypatch)
    seen = {}

    def fake_read_all(user_id):
        seen["user_id"] = user_id
        return {"updated": 4}

    monkeypatch.setattr("service.notification_service.mark_all_read", fake_read_all)
    resp = client.put("/api/notifications/read-all", headers=_HEADER)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["updated"] == 4
    assert seen["user_id"] == 7


def test_all_new_endpoints_require_login(client):
    """三个新增接口均需登录（未带 token → 401/1002）。"""
    from common.exception import UnauthorizedError

    def deny(token, allow_roles):
        raise UnauthorizedError()

    from service import auth_service

    saved = auth_service.check_permission
    auth_service.check_permission = deny
    try:
        for method, path in (
            ("get", "/api/notifications/v2"),
            ("get", "/api/notifications/stats"),
            ("put", "/api/notifications/read-all"),
        ):
            resp = getattr(client, method)(path, headers=_HEADER)
            assert resp.status_code == 401
            assert resp.get_json()["code"] == 1002
    finally:
        auth_service.check_permission = saved
