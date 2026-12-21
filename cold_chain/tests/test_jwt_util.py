"""JWT 工具单元测试：签发、校验、过期、撤销与 token 提取。"""

from datetime import datetime, timedelta

import jwt
import pytest

from common import jwt_util


@pytest.fixture(autouse=True)
def stub_config(monkeypatch):
    """替换安全配置读取，清空撤销集合。"""
    monkeypatch.setattr(
        jwt_util,
        "get_security_config",
        lambda: {"token_expire_hours": 2, "token_secret": "test-secret"},
    )
    jwt_util._revoked_tokens.clear()


def test_generate_and_verify_token():
    """签发的 token 可解析出用户身份与角色。"""
    token = jwt_util.generate_token({"id": 1, "username": "admin", "role": "admin"})
    payload = jwt_util.verify_token(token)
    assert payload["username"] == "admin"
    assert payload["role"] == "admin"
    assert payload["user_id"] == 1


def test_verify_empty_token():
    """空 token 与 None 均返回 None。"""
    assert jwt_util.verify_token("") is None
    assert jwt_util.verify_token(None) is None


def test_verify_expired_token():
    """已过期 token 返回 None。"""
    expired = jwt.encode(
        {"user_id": 1, "exp": datetime.utcnow() - timedelta(hours=1)},
        "test-secret",
        algorithm="HS256",
    )
    assert jwt_util.verify_token(expired) is None


def test_revoke_token():
    """撤销后的 token 校验失败。"""
    token = jwt_util.generate_token({"id": 1, "username": "admin", "role": "admin"})
    assert jwt_util.revoke_token(token) is True
    assert jwt_util.verify_token(token) is None


def test_extract_token():
    """Bearer 头提取 token，格式错误返回 None。"""
    assert jwt_util.extract_token("Bearer abc") == "abc"
    assert jwt_util.extract_token("abc") is None
    assert jwt_util.extract_token(None) is None
