"""自定义业务异常：字段与错误码映射见 error_spec.md。"""

from common.resp import fail

# 全局唯一映射表：错误码 -> HTTP 状态码，禁止各模块自行指定
HTTP_STATUS_MAP = {
    0: 200,
    1001: 400,
    1002: 401,
    1003: 403,
    1004: 404,
    1005: 500,
    2001: 401,
    2002: 401,
    2003: 404,
    2004: 409,
    2005: 422,
    2006: 400,
    3001: 409,
    3002: 409,
    3003: 422,
    3004: 409,
    3005: 404,
    3006: 422,
    3007: 404,
    3008: 403,
    4002: 400,
    4003: 404,
    4004: 422,
    4005: 400,
    5001: 422,
    5002: 400,
    5003: 404,
    5004: 404,
    5005: 403,
}


class BusinessError(Exception):
    """业务异常基类：携带 code / http_status / message 三个字段。"""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        # http_status 由统一映射表赋值，避免同一错误码出现不同状态码
        self.http_status = HTTP_STATUS_MAP.get(code, 500)
        super().__init__(message)

    def to_response(self):
        """转为统一失败响应体，格式由 common/resp.py 定义。"""
        return fail(self.code, self.message)


class ValidationError(BusinessError):
    """1001 参数校验失败。"""

    def __init__(self, message="请求参数校验失败"):
        super().__init__(1001, message)


class UnauthorizedError(BusinessError):
    """1002 未登录或凭证无效。"""

    def __init__(self, message="未登录或凭证无效"):
        super().__init__(1002, message)


class AccountOrPasswordError(BusinessError):
    """2001 账号或密码错误（不区分账号不存在与密码错误）。"""

    def __init__(self, message="账号或密码错误"):
        super().__init__(2001, message)


class AccountDisabledError(BusinessError):
    """2002 账号已禁用。"""

    def __init__(self, message="账号已禁用"):
        super().__init__(2002, message)


class ForbiddenError(BusinessError):
    """1003 通用权限不足。"""

    def __init__(self, message="权限不足"):
        super().__init__(1003, message)


class RoleChangeForbiddenError(BusinessError):
    """2005 禁止修改自身角色。"""

    def __init__(self, message="禁止修改自身角色"):
        super().__init__(2005, message)


class ColdStorageExistsError(BusinessError):
    """3001 冷库编号重复。"""

    def __init__(self, message="冷库编号重复"):
        super().__init__(3001, message)


class VehicleExistsError(BusinessError):
    """3002 车牌号重复。"""

    def __init__(self, message="车牌号重复"):
        super().__init__(3002, message)


class ThresholdConfigError(BusinessError):
    """3003 阈值大小关系不满足。"""

    def __init__(self, message="阈值大小关系不满足，须满足 L < H"):
        super().__init__(3003, message)


class BatchStatusError(BusinessError):
    """3006 批次流转状态顺序不符。"""

    def __init__(self, message="批次流转状态顺序不符"):
        super().__init__(3006, message)


class AlarmAlreadyConfirmedError(BusinessError):
    """4004 告警已确认，不可重复确认。"""

    def __init__(self, message="告警已确认，不可重复确认"):
        super().__init__(4004, message)


class QualityRemarkRequiredError(BusinessError):
    """5001 存在未处理告警且判合格时备注必填。"""

    def __init__(self, message="存在未处理告警，判定合格时必须填写备注"):
        super().__init__(5001, message)


# TODO: 其余错误码异常类按 error_spec.md 表 1 逐步补齐
