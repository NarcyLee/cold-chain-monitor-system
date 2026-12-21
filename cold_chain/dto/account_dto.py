"""账号管理相关 DTO：新增账号、修改状态/角色、重置密码。"""

from common.enums import Role
from common.exception import InvalidRoleError, ValidationError
from common.validators import require_length, require_one_of, validate_username
from dto.base import BaseDTO

# 角色合法取值（str 混入枚举，字符串值可直接比较）
_ROLES = [Role.ADMIN, Role.OPERATOR, Role.INSPECTOR]


class AccountCreateDTO(BaseDTO):
    """新增账号：账号（格式校验）+ 密码（长度）+ 角色（枚举）。"""

    def __init__(self, username, password, role):
        self.username = username
        self.password = password
        self.role = role

    @classmethod
    def parse(cls, data):
        username = validate_username(data.get("username"))
        password = require_length(data.get("password"), "密码", min_len=8, max_len=64)
        role = require_one_of(
            data.get("role"), "角色", _ROLES, error_factory=InvalidRoleError
        )
        return cls(username, password, role)


class AccountUpdateDTO(BaseDTO):
    """修改账号状态或角色：至少提供一项，字段白名单之外的键忽略。"""

    _ALLOWED = ("status", "role")

    def __init__(self, fields):
        self.fields = fields

    @classmethod
    def parse(cls, data):
        fields = {}
        if "status" in data:
            raw = data["status"]
            if raw in (0, 1, "0", "1"):
                fields["status"] = int(raw)
            else:
                raise ValidationError("账号状态取值非法")
        if "role" in data:
            fields["role"] = require_one_of(
                data["role"], "角色", _ROLES, error_factory=InvalidRoleError
            )
        if not fields:
            raise ValidationError("至少提供一项修改内容")
        return cls(fields)


class PasswordResetDTO(BaseDTO):
    """重置密码：新密码长度 8~64。"""

    def __init__(self, new_password):
        self.new_password = new_password

    @classmethod
    def parse(cls, data):
        new_password = require_length(
            data.get("new_password"), "新密码", min_len=8, max_len=64
        )
        return cls(new_password)
