"""认证相关 DTO。"""

from common.validators import require_not_blank, validate_username
from dto.base import BaseDTO


class LoginDTO(BaseDTO):
    """登录请求：账号 + 密码。

    账号按统一格式校验（1001），密码只做非空校验，不在此处校验强度，
    以免历史弱口令账号无法登录；登录成败判定仍由业务层完成（2001/2002）。
    """

    def __init__(self, username, password):
        self.username = username
        self.password = password

    @classmethod
    def parse(cls, data):
        username = validate_username(data.get("username"))
        password = require_not_blank(data.get("password"), "密码")
        return cls(username, password)
