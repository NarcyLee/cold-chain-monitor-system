"""手机号验证码登录与个人安全 DTO（FR-24）：发送验证码、验证码登录、绑定手机号、
忘记密码重置、企业负责人首次登录强制修改。

统一复用 common/validators.py 的手机号、验证码、账号与长度校验口径，
密码强度沿用企业注册/员工注册的 8~64 字符口径。
"""

from common.constants import SMS_SCENES
from common.validators import (
    require_length,
    require_one_of,
    validate_phone,
    validate_sms_code,
    validate_username,
)
from dto.base import BaseDTO


class SmsCodeSendDTO(BaseDTO):
    """发送模拟验证码：手机号 + 场景（login/reset_password/bind_phone）。"""

    def __init__(self, phone, scene):
        self.phone = phone
        self.scene = scene

    @classmethod
    def parse(cls, data):
        phone = validate_phone(data.get("phone"))
        scene = require_one_of(data.get("scene"), "验证码场景", SMS_SCENES)
        return cls(phone, scene)


class SmsLoginDTO(BaseDTO):
    """手机号 + 验证码登录。"""

    def __init__(self, phone, code):
        self.phone = phone
        self.code = code

    @classmethod
    def parse(cls, data):
        phone = validate_phone(data.get("phone"))
        code = validate_sms_code(data.get("code"))
        return cls(phone, code)


class PhoneBindDTO(BaseDTO):
    """个人中心绑定手机号：手机号 + 该手机号在 bind_phone 场景下的验证码。"""

    def __init__(self, phone, code):
        self.phone = phone
        self.code = code

    @classmethod
    def parse(cls, data):
        phone = validate_phone(data.get("phone"))
        code = validate_sms_code(data.get("code"))
        return cls(phone, code)


class PasswordResetBySmsDTO(BaseDTO):
    """忘记密码：手机号 + 验证码 + 新密码（8~64 字符）。"""

    def __init__(self, phone, code, new_password):
        self.phone = phone
        self.code = code
        self.new_password = new_password

    @classmethod
    def parse(cls, data):
        phone = validate_phone(data.get("phone"))
        code = validate_sms_code(data.get("code"))
        new_password = require_length(
            data.get("new_password"), "新密码", min_len=8, max_len=64
        )
        return cls(phone, code, new_password)


class ForceChangeDTO(BaseDTO):
    """企业负责人首次登录强制修改：新账号名称 + 新密码（8~64）+ 可选昵称。"""

    def __init__(self, username, new_password, nickname):
        self.username = username
        self.new_password = new_password
        self.nickname = nickname

    @classmethod
    def parse(cls, data):
        username = validate_username(data.get("username"))
        new_password = require_length(
            data.get("new_password"), "新密码", min_len=8, max_len=64
        )
        raw_nickname = data.get("nickname")
        nickname = (
            require_length(raw_nickname, "昵称", min_len=1, max_len=64)
            if raw_nickname not in (None, "")
            else None
        )
        return cls(username, new_password, nickname)
