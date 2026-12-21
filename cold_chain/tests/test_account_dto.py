"""账号 DTO 单元测试：账号格式、密码长度、角色取值与字段白名单。"""

import pytest

from common.constants import ROLE_OPERATOR
from common.exception import InvalidRoleError, ValidationError
from dto.account_dto import AccountCreateDTO, AccountUpdateDTO, PasswordResetDTO


def test_account_create_ok():
    """合法账号 DTO。"""
    dto = AccountCreateDTO.from_dict(
        {"username": "operator01", "password": "pass12345", "role": ROLE_OPERATOR}
    )
    assert dto.username == "operator01"
    assert dto.password == "pass12345"


def test_account_create_bad_username():
    """账号格式非法 → 1001。"""
    with pytest.raises(ValidationError):
        AccountCreateDTO.from_dict(
            {"username": "1bad", "password": "pass12345", "role": ROLE_OPERATOR}
        )


def test_account_create_short_password():
    """密码过短 → 1001。"""
    with pytest.raises(ValidationError):
        AccountCreateDTO.from_dict(
            {"username": "op01", "password": "123", "role": ROLE_OPERATOR}
        )


def test_account_create_bad_role():
    """角色非法 → 2006。"""
    with pytest.raises(InvalidRoleError) as exc:
        AccountCreateDTO.from_dict(
            {"username": "op01", "password": "pass12345", "role": "unknown"}
        )
    assert exc.value.code == 2006


def test_account_update_ok():
    """状态与角色均可修改，值被规范化。"""
    dto = AccountUpdateDTO.from_dict({"status": "0", "role": ROLE_OPERATOR})
    assert dto.fields["status"] == 0
    assert dto.fields["role"] == ROLE_OPERATOR


def test_account_update_empty():
    """空修改 → 1001。"""
    with pytest.raises(ValidationError):
        AccountUpdateDTO.from_dict({})


def test_account_update_bad_status():
    """状态非法 → 1001。"""
    with pytest.raises(ValidationError):
        AccountUpdateDTO.from_dict({"status": 9})


def test_account_update_ignores_unknown_fields():
    """白名单之外的字段忽略。"""
    dto = AccountUpdateDTO.from_dict({"username": "x", "status": 1})
    assert "username" not in dto.fields
    assert dto.fields["status"] == 1


def test_password_reset_ok():
    """合法新密码。"""
    assert (
        PasswordResetDTO.from_dict({"new_password": "newpass123"}).new_password
        == "newpass123"
    )


def test_password_reset_short():
    """新密码过短 → 1001。"""
    with pytest.raises(ValidationError):
        PasswordResetDTO.from_dict({"new_password": "123"})
