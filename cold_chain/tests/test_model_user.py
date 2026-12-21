"""用户 DAO 单元测试：筛选分页、计数、查询与动态 SET 白名单。"""

import pytest

from model import user_model

_CALLS = []


@pytest.fixture(autouse=True)
def stub_db(monkeypatch):
    """替换数据访问函数，记录 SQL 与参数。"""
    _CALLS.clear()

    def fake_query(sql, params=()):
        _CALLS.append(("query", sql, params))
        if "COUNT(*)" in sql:
            return [{"total": 5}]
        return [{"id": 1, "username": "admin", "role": "admin", "status": 1}]

    def fake_update(sql, params=()):
        _CALLS.append(("update", sql, params))
        return 1

    monkeypatch.setattr(user_model, "execute_query", fake_query)
    monkeypatch.setattr(user_model, "execute_update", fake_update)


def test_list_users_filters_and_pagination():
    """账号、角色、状态筛选拼入参数化 WHERE，分页偏移正确。"""
    user_model.list_users({"username": "ad", "role": "admin", "status": "1"}, 2, 10)
    _kind, sql, params = _CALLS[-1]
    assert "username LIKE %s" in sql
    assert "role = %s" in sql
    assert "status = %s" in sql
    assert "password_hash" not in sql
    assert params[-2:] == (10, 10)


def test_list_users_total():
    """计数查询复用筛选条件。"""
    user_model.list_users_total({"role": "admin"})
    _kind, sql, params = _CALLS[-1]
    assert "COUNT(*)" in sql
    assert params == ("admin",)


def test_get_user_by_username():
    """按账号查询时 SELECT 含 password_hash（登录校验需要）。"""
    row = user_model.get_user_by_username("admin")
    assert row["username"] == "admin"
    assert "password_hash" in _CALLS[-1][1]


def test_insert_user():
    """新增账号参数化写入。"""
    user_model.insert_user(
        {"username": "u", "password_hash": "h", "role": "operator", "status": 1}
    )
    _kind, sql, params = _CALLS[-1]
    assert "INSERT INTO t_user" in sql
    assert params == ("u", "h", "operator", 1)


def test_update_user_whitelist():
    """动态 SET 仅白名单字段，非法字段忽略。"""
    user_model.update_user(7, {"role": "admin", "evil": "x"})
    _kind, sql, params = _CALLS[-1]
    assert sql == "UPDATE t_user SET role = %s WHERE id = %s"
    assert params == ("admin", 7)
