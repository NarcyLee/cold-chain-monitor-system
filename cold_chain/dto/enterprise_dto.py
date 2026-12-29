"""企业多租户与个人中心 DTO（FR-23）：企业注册、邀请码生成、员工注册、成员管理、昵称修改。"""

import re

from common.constants import INVITE_TARGET_ROLES, OWNER_INVITE_TARGET_ROLES
from common.exception import InvalidRoleError, ValidationError
from common.validators import (
    optional_positive_int,
    optional_text,
    require_length,
    require_one_of,
    validate_username,
)
from dto.base import BaseDTO

# 联系电话：数字、+、-、空格，长度 5~32
_PHONE_PATTERN = re.compile(r"^[0-9+\-\s]{5,32}$")


class EnterpriseRegisterDTO(BaseDTO):
    """企业注册：企业名称 + 联系人 + 联系电话（admin_username/admin_password 自定义可选）。

    负责人账号允许注册时自定义；未填时由服务层沿用兼容兜底生成
    ent<企业ID>admin，不纳入成员自动编码规则、不占用成员流水号。
    """

    def __init__(
        self,
        enterprise_name,
        contact_person,
        contact_phone,
        admin_username,
        admin_password,
    ):
        self.enterprise_name = enterprise_name
        self.contact_person = contact_person
        self.contact_phone = contact_phone
        self.admin_username = admin_username
        self.admin_password = admin_password

    @classmethod
    def parse(cls, data):
        name = require_length(
            data.get("enterprise_name"), "企业名称", min_len=2, max_len=128
        )
        contact_person = require_length(
            data.get("contact_person"), "联系人", min_len=1, max_len=64
        )
        phone = require_length(data.get("contact_phone"), "联系电话", min_len=5, max_len=32)
        if not _PHONE_PATTERN.match(phone):
            raise ValidationError("联系电话格式非法")
        admin_username = None
        if data.get("admin_username"):
            admin_username = validate_username(data.get("admin_username"))
        admin_password = None
        if data.get("admin_password"):
            admin_password = require_length(
                data.get("admin_password"), "管理员初始密码", min_len=8, max_len=64
            )
        return cls(name, contact_person, phone, admin_username, admin_password)


class InviteCreateDTO(BaseDTO):
    """生成邀请码：目标角色（企业管理员/操作员/质检员）+ 有效期小时数（1~720，默认 24）。

    负责人可生成企业管理员、操作员、质检员邀请码；企业管理员仅可生成操作员、
    质检员邀请码，角色范围由 service 按当前登录人角色二次强制校验。
    """

    def __init__(self, target_role, expires_hours):
        self.target_role = target_role
        self.expires_hours = expires_hours

    @classmethod
    def parse(cls, data):
        target_role = require_one_of(
            data.get("target_role"),
            "目标角色",
            OWNER_INVITE_TARGET_ROLES,
            error_factory=InvalidRoleError,
        )
        raw_hours = data.get("expires_hours")
        if raw_hours in (None, ""):
            expires_hours = 24
        else:
            expires_hours = optional_positive_int(raw_hours, "有效期小时数")
            if expires_hours is None:
                expires_hours = 24
            if expires_hours > 720:
                raise ValidationError("有效期小时数不能超过 720")
        return cls(target_role, expires_hours)


class EmployeeRegisterDTO(BaseDTO):
    """员工邀请注册：密码 + 邀请码 + 企业名称 + 可选昵称（账号由后端自动生成）。

    不再接收客户端自定义账号：后端按「E<企业ID>_<角色标识>_<4位流水号>」自动生成，
    流水号永久不回收；昵称可选且允许重复（不唯一，未填默认同自动账号）。
    企业名称须与邀请码所属企业一致（service 层校验，不一致 9111）。
    """

    def __init__(self, password, invite_code, enterprise_name, nickname):
        self.password = password
        self.invite_code = invite_code
        self.enterprise_name = enterprise_name
        self.nickname = nickname

    @classmethod
    def parse(cls, data):
        password = require_length(data.get("password"), "密码", min_len=8, max_len=64)
        invite_code = require_length(
            data.get("invite_code"), "邀请码", min_len=1, max_len=64
        )
        enterprise_name = require_length(
            data.get("enterprise_name"), "企业名称", min_len=2, max_len=128
        )
        nickname = optional_text(data.get("nickname"), max_len=64)
        return cls(password, invite_code, enterprise_name, nickname)


class MemberUpdateDTO(BaseDTO):
    """企业超级管理员修改本企业成员：状态（0/1）或角色（operator/inspector）。"""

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
                data["role"],
                "角色",
                INVITE_TARGET_ROLES,
                error_factory=InvalidRoleError,
            )
        if not fields:
            raise ValidationError("至少提供一项修改内容")
        return cls(fields)


class ProfileUpdateDTO(BaseDTO):
    """个人中心修改昵称：1~64 字符。"""

    def __init__(self, nickname):
        self.nickname = nickname

    @classmethod
    def parse(cls, data):
        nickname = require_length(data.get("nickname"), "昵称", min_len=1, max_len=64)
        return cls(nickname)
