"""账号服务单元测试：新增判重、自身改角色拦截、账号不存在、启停与重置密码。

monkeypatch 替换 user_model 与哈希/日志，不连数据库。
"""

import pytest

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.exception import (
    AccountExistsError,
    AccountNotFoundError,
    InvalidRoleError,
    RoleChangeForbiddenError,
    ValidationError,
)
from service import user_service

_CALLS = {"insert": [], "update": [], "logs": []}
_STATE = {"by_name": None, "by_id": None}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换数据访问、哈希与日志写入。"""
    _CALLS["insert"].clear()
    _CALLS["update"].clear()
    _CALLS["logs"].clear()
    _STATE["by_name"] = None
    _STATE["by_id"] = None

    def fake_get_by_name(name):
        # 新增成功后返回新账号，模拟插入后的回查
        if _CALLS["insert"]:
            return {
                "id": 2,
                "username": name,
                "role": ROLE_OPERATOR,
                "status": 1,
                "created_at": "2026-12-09T10:00:00",
                "password_hash": "hashed:pass12345",
            }
        return _STATE["by_name"]

    monkeypatch.setattr("model.user_model.get_user_by_username", fake_get_by_name)
    monkeypatch.setattr("model.user_model.get_user_by_id", lambda uid: _STATE["by_id"])
    monkeypatch.setattr(
        "model.user_model.insert_user",
        lambda data: _CALLS["insert"].append(data) or 1,
    )
    monkeypatch.setattr(
        "model.user_model.update_user",
        lambda uid, fields: _CALLS["update"].append((uid, fields)) or 1,
    )
    monkeypatch.setattr(user_service, "hash_password", lambda pwd: "hashed:" + pwd)
    monkeypatch.setattr(
        user_service, "write_log", lambda *args, **kwargs: _CALLS["logs"].append(args)
    )


def test_create_user_ok():
    """合法账号 → 密码带盐哈希入库，返回值不含哈希。"""
    result = user_service.create_user(
        {"username": "newuser", "password": "pass12345", "role": ROLE_OPERATOR}, "admin"
    )
    assert result["username"] == "newuser"
    assert "password_hash" not in result
    assert _CALLS["insert"][0]["password_hash"] == "hashed:pass12345"


def test_create_duplicate():
    """账号已存在 → 2004，不写库。"""
    _STATE["by_name"] = {"id": 1, "username": "admin"}
    with pytest.raises(AccountExistsError) as exc:
        user_service.create_user(
            {"username": "admin", "password": "pass12345", "role": ROLE_ADMIN}, "admin"
        )
    assert exc.value.code == 2004
    assert _CALLS["insert"] == []


def test_create_invalid_role():
    """角色非法 → 2006。"""
    with pytest.raises(InvalidRoleError) as exc:
        user_service.create_user(
            {"username": "newuser", "password": "pass12345", "role": "superuser"},
            "admin",
        )
    assert exc.value.code == 2006


def test_create_short_password():
    """密码过短 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        user_service.create_user(
            {"username": "newuser", "password": "123", "role": ROLE_OPERATOR}, "admin"
        )
    assert exc.value.code == 1001


def test_update_self_role_rejected():
    """修改自身角色 → 2005，不写库。"""
    _STATE["by_id"] = {"id": 1, "username": "admin", "role": ROLE_ADMIN, "status": 1}
    with pytest.raises(RoleChangeForbiddenError) as exc:
        user_service.update_user(1, {"role": ROLE_OPERATOR}, "admin")
    assert exc.value.code == 2005
    assert _CALLS["update"] == []


def test_update_other_account_ok():
    """修改他人状态 → 写入一次。"""
    _STATE["by_id"] = {"id": 2, "username": "op", "role": ROLE_OPERATOR, "status": 1}
    user_service.update_user(2, {"status": 0}, "admin")
    assert _CALLS["update"][0] == (2, {"status": 0})


def test_update_not_found():
    """账号不存在 → 2003。"""
    with pytest.raises(AccountNotFoundError) as exc:
        user_service.update_user(99, {"status": 0}, "admin")
    assert exc.value.code == 2003


def test_reset_password():
    """重置密码 → 新密码哈希入库。"""
    _STATE["by_id"] = {"id": 2, "username": "op", "role": ROLE_OPERATOR, "status": 1}
    result = user_service.reset_password(2, {"new_password": "newpass123"}, "admin")
    assert result["username"] == "op"
    assert _CALLS["update"][0][1]["password_hash"] == "hashed:newpass123"
