"""认证服务单元测试：登录成功、密码错误、账号禁用与参数校验。

monkeypatch 替换用户查询、密码校验、token 签发与日志写入，不连数据库、
不签发真实 JWT。
"""

import pytest

from common.constants import ROLE_OPERATOR, STATUS_USER_DISABLED, STATUS_USER_ENABLED
from common.exception import (
    AccountDisabledError,
    AccountOrPasswordError,
    ValidationError,
)
from service import auth_service

_STATE = {"user": None}
_LOGS = []

_USER = {
    "id": 1,
    "username": "admin",
    "role": ROLE_OPERATOR,
    "status": STATUS_USER_ENABLED,
    "password_hash": "hash",
}


@pytest.fixture(autouse=True)
def stub_deps(monkeypatch):
    """替换登录依赖：用户查询、密码校验、token 与日志。"""
    _STATE["user"] = None
    _LOGS.clear()

    monkeypatch.setattr(
        "model.user_model.get_user_by_username", lambda name: _STATE["user"]
    )
    monkeypatch.setattr(
        auth_service, "verify_password", lambda pwd, hashed: pwd == "good"
    )
    monkeypatch.setattr(auth_service, "generate_token", lambda user: "TOKEN")
    monkeypatch.setattr(
        auth_service, "write_log", lambda *args, **kwargs: _LOGS.append(args)
    )


def test_login_ok():
    """密码正确且账号启用 → 返回 token，且不回传密码哈希。"""
    _STATE["user"] = dict(_USER)
    result = auth_service.login("admin", "good", "127.0.0.1")
    assert result["token"] == "TOKEN"
    assert "password_hash" not in result["user"]


def test_login_wrong_password():
    """密码错误 → 2001，并写 login_failed 日志。"""
    _STATE["user"] = dict(_USER)
    with pytest.raises(AccountOrPasswordError) as exc:
        auth_service.login("admin", "bad", "127.0.0.1")
    assert exc.value.code == 2001
    assert any(log[1] == "login_failed" for log in _LOGS)


def test_login_unknown_account():
    """账号不存在与密码错误同口径 2001，避免账号枚举。"""
    _STATE["user"] = None
    with pytest.raises(AccountOrPasswordError) as exc:
        auth_service.login("ghost", "good", "127.0.0.1")
    assert exc.value.code == 2001


def test_login_disabled():
    """账号禁用 → 2002。"""
    _STATE["user"] = dict(_USER, status=STATUS_USER_DISABLED)
    with pytest.raises(AccountDisabledError) as exc:
        auth_service.login("admin", "good", "127.0.0.1")
    assert exc.value.code == 2002


def test_login_missing_password():
    """密码为空 → DTO 抛 1001，不触达数据层。"""
    with pytest.raises(ValidationError) as exc:
        auth_service.login("admin", "", "127.0.0.1")
    assert exc.value.code == 1001
