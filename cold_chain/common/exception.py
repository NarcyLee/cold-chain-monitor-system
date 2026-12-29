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
    1006: 429,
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
    3009: 404,
    3010: 400,
    3011: 400,
    3012: 404,
    3013: 409,
    # 冷链批次流转流水线（车辆状态与出库调度）
    3014: 409,
    3015: 409,
    3016: 422,
    # 车辆温湿度调节申请单
    3018: 404,
    3019: 409,
    4002: 400,
    4003: 404,
    4004: 422,
    4005: 400,
    5001: 422,
    5002: 400,
    5003: 404,
    5004: 404,
    5005: 403,
    # 路线 A-3 质检照片上传模块
    5006: 400,
    5007: 413,
    5008: 404,
    6001: 404,
    7001: 404,
    7002: 409,
    # FR-22 设备维保工单模块
    7003: 404,
    7004: 400,
    7005: 422,
    # FR-18 数据字典/参数配置模块
    8001: 409,
    8002: 404,
    # FR-19 API 网关层
    9001: 413,
    9002: 403,
    # FR-23 企业多租户 + 邀请码 + 个人中心模块
    9101: 409,
    9102: 404,
    9103: 400,
    9104: 400,
    9105: 409,
    9106: 400,
    9107: 413,
    9108: 403,
    9109: 404,
    9110: 400,
    9111: 400,
    9112: 409,
    # FR-24 手机号验证码登录 + 企业负责人首次登录强制修改模块
    9201: 400,
    9202: 409,
    9203: 429,
    9204: 400,
    9205: 400,
    9206: 404,
    9207: 403,
    9208: 400,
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


class PathNotFoundError(BusinessError):
    """1004 请求路径或方法不存在。"""

    def __init__(self, message="请求路径或方法不存在"):
        super().__init__(1004, message)


class InternalServerError(BusinessError):
    """1005 服务端内部错误。"""

    def __init__(self, message="服务端内部错误"):
        super().__init__(1005, message)


class AccountNotFoundError(BusinessError):
    """2003 账号不存在。"""

    def __init__(self, message="账号不存在"):
        super().__init__(2003, message)


class AccountExistsError(BusinessError):
    """2004 账号已存在（用户名冲突）。"""

    def __init__(self, message="账号已存在"):
        super().__init__(2004, message)


class InvalidRoleError(BusinessError):
    """2006 角色取值非法。"""

    def __init__(self, message="角色取值非法"):
        super().__init__(2006, message)


class BatchExistsError(BusinessError):
    """3004 批次编号重复。"""

    def __init__(self, message="批次编号重复"):
        super().__init__(3004, message)


class BatchNotFoundError(BusinessError):
    """3005 批次不存在。"""

    def __init__(self, message="批次不存在"):
        super().__init__(3005, message)


class VehicleBindingError(BusinessError):
    """3007 绑定车辆档案不存在或出库未绑定车辆。

    注意：error_spec.md 表 1 标注该码对应 404 / 422 两种状态，统一映射表
    HTTP_STATUS_MAP 取 404，此处严格按映射表赋值，不在本类中另指状态码。
    """

    def __init__(self, message="绑定车辆档案不存在或出库未绑定车辆"):
        super().__init__(3007, message)


class BatchFlowForbiddenError(BusinessError):
    """3008 质检员无权修改批次流转数据（业务细分权限拦截）。"""

    def __init__(self, message="质检员无权修改批次流转数据"):
        super().__init__(3008, message)


class TimeRangeError(BusinessError):
    """4002 时间段参数不合法（格式错误或起始晚于结束）。"""

    def __init__(self, message="时间段参数不合法"):
        super().__init__(4002, message)


class AlarmNotFoundError(BusinessError):
    """4003 告警记录不存在。"""

    def __init__(self, message="告警记录不存在"):
        super().__init__(4003, message)


class InvalidAlarmTypeError(BusinessError):
    """4005 告警类型取值非法。"""

    def __init__(self, message="告警类型取值非法"):
        super().__init__(4005, message)


class InvalidQualityResultError(BusinessError):
    """5002 质检结论取值非法。"""

    def __init__(self, message="质检结论取值非法"):
        super().__init__(5002, message)


class QualityCheckNotFoundError(BusinessError):
    """5003 质检单不存在。"""

    def __init__(self, message="质检单不存在"):
        super().__init__(5003, message)


class TraceBatchNotFoundError(BusinessError):
    """5004 溯源批次编号不存在。"""

    def __init__(self, message="溯源批次编号不存在"):
        super().__init__(5004, message)


class QualitySubmitForbiddenError(BusinessError):
    """5005 当前角色不允许提交质检（业务细分权限拦截）。"""

    def __init__(self, message="当前角色不允许提交质检"):
        super().__init__(5005, message)


class TransportRouteNotFoundError(BusinessError):
    """3009 运输路线不存在。"""

    def __init__(self, message="运输路线不存在"):
        super().__init__(3009, message)


class RouteStatusError(BusinessError):
    """3010 运输路线状态非法（取值或流转不合法）。"""

    def __init__(self, message="运输路线状态非法"):
        super().__init__(3010, message)


class ThresholdTemplateNotFoundError(BusinessError):
    """3012 品类阈值模板不存在。"""

    def __init__(self, message="品类阈值模板不存在"):
        super().__init__(3012, message)


class ThresholdTemplateExistsError(BusinessError):
    """3013 品类阈值模板重复（同一品类已存在模板）。"""

    def __init__(self, message="该品类阈值模板已存在"):
        super().__init__(3013, message)


class ReportRangeTooWideError(BusinessError):
    """3011 报表导出范围过大（未收窄条件、时间跨度过长或批次数超限）。"""

    def __init__(self, message="报表导出范围过大，请收窄批次或时间条件"):
        super().__init__(3011, message)


class NotificationNotFoundError(BusinessError):
    """6001 通知不存在或不属于当前用户（统一口径，避免泄露他人通知是否存在）。"""

    def __init__(self, message="通知不存在"):
        super().__init__(6001, message)


class RateLimitError(BusinessError):
    """1006 请求过于频繁，触发简易限流（429）。"""

    def __init__(self, retry_after=60):
        # retry_after 仅用于提示，不参与 HTTP 响应头拼装，避免各模块自行指定头
        self.retry_after = retry_after
        super().__init__(1006, "请求过于频繁，请 %d 秒后重试" % retry_after)


class EquipmentNotFoundError(BusinessError):
    """7001 设备不存在（404）。"""

    def __init__(self, message="设备不存在"):
        super().__init__(7001, message)


class EquipmentExistsError(BusinessError):
    """7002 设备编号重复（409）。"""

    def __init__(self, message="设备编号已存在"):
        super().__init__(7002, message)


class DictEntryExistsError(BusinessError):
    """8001 字典条目重复（同类型+编码，409）。"""

    def __init__(self, message="该字典条目已存在"):
        super().__init__(8001, message)


class ConfigKeyExistsError(BusinessError):
    """8001 系统参数键重复（409）。"""

    def __init__(self, message="该参数键已存在"):
        super().__init__(8001, message)


class DictEntryNotFoundError(BusinessError):
    """8002 字典条目不存在（404）。"""

    def __init__(self, message="字典条目不存在"):
        super().__init__(8002, message)


class ConfigNotFoundError(BusinessError):
    """8002 系统参数不存在（404）。"""

    def __init__(self, message="系统参数不存在"):
        super().__init__(8002, message)


class GatewayPayloadTooLargeError(BusinessError):
    """9001 请求体超过网关上限（413）。"""

    def __init__(self, message="请求体过大"):
        super().__init__(9001, message)


class GatewayBlockedError(BusinessError):
    """9002 请求来源 IP 被网关黑名单拦截（403）。"""

    def __init__(self, message="请求来源被拒绝"):
        super().__init__(9002, message)


class PhotoTypeError(BusinessError):
    """5006 质检照片文件类型非法（400）。"""

    def __init__(self, message="照片文件类型不支持，仅允许 jpg/jpeg/png/gif/webp"):
        super().__init__(5006, message)


class PhotoTooLargeError(BusinessError):
    """5007 质检照片文件超过大小上限（413）。"""

    def __init__(self, message="照片文件过大"):
        super().__init__(5007, message)


class PhotoNotFoundError(BusinessError):
    """5008 质检照片不存在或不属于当前批次（404）。"""

    def __init__(self, message="质检照片不存在"):
        super().__init__(5008, message)


class MaintenanceOrderNotFoundError(BusinessError):
    """7003 维保工单不存在（404）。"""

    def __init__(self, message="维保工单不存在"):
        super().__init__(7003, message)


class MaintenanceStatusError(BusinessError):
    """7004 维保工单状态非法（400）。"""

    def __init__(self, message="维保工单状态非法"):
        super().__init__(7004, message)


class CalibrationTimeOrderError(BusinessError):
    """7005 下次校准时间必须晚于维保时间（422）。"""

    def __init__(self, message="下次校准时间必须晚于维保时间"):
        super().__init__(7005, message)


class EnterpriseNameExistsError(BusinessError):
    """9101 企业名称已存在（409）。"""

    def __init__(self, message="企业名称已存在"):
        super().__init__(9101, message)


class EnterpriseNotFoundError(BusinessError):
    """9102 企业不存在（404）。"""

    def __init__(self, message="企业不存在"):
        super().__init__(9102, message)


class InviteCodeInvalidError(BusinessError):
    """9103 邀请码不存在或无效（400）。"""

    def __init__(self, message="邀请码无效"):
        super().__init__(9103, message)


class InviteCodeExpiredError(BusinessError):
    """9104 邀请码已过期（400）。"""

    def __init__(self, message="邀请码已过期"):
        super().__init__(9104, message)


class InviteCodeUsedError(BusinessError):
    """9105 邀请码已被使用（409）。"""

    def __init__(self, message="邀请码已被使用"):
        super().__init__(9105, message)


class AvatarTypeError(BusinessError):
    """9106 头像文件类型不支持（400）。"""

    def __init__(self, message="头像文件类型不支持，仅允许 jpg/jpeg/png/gif/webp"):
        super().__init__(9106, message)


class AvatarTooLargeError(BusinessError):
    """9107 头像文件超过大小上限（413）。"""

    def __init__(self, message="头像文件过大"):
        super().__init__(9107, message)


class EnterpriseNotBoundError(BusinessError):
    """9108 当前账号未归属任何企业，无法执行企业级操作（403）。"""

    def __init__(self, message="当前账号未归属企业，无法执行该操作"):
        super().__init__(9108, message)


class EnterpriseMemberNotFoundError(BusinessError):
    """9109 企业成员不存在或不属于当前企业（404）。"""

    def __init__(self, message="企业成员不存在"):
        super().__init__(9109, message)


class InviteCreateError(BusinessError):
    """9110 邀请码生成参数或目标角色非法（400）。"""

    def __init__(self, message="邀请码生成参数非法"):
        super().__init__(9110, message)


class EnterpriseNameMismatchError(BusinessError):
    """9111 企业名称与邀请码所属企业不一致（400）。"""

    def __init__(self, message="企业名称与邀请码所属企业不一致"):
        super().__init__(9111, message)


class AccountSerialExhaustedError(BusinessError):
    """9112 企业成员账号 4 位流水号已用尽（409）。"""

    def __init__(self, message="企业成员账号流水号已达 4 位上限（9999）"):
        super().__init__(9112, message)


class InvalidPhoneError(BusinessError):
    """9201 手机号格式非法（400）。"""

    def __init__(self, message="手机号格式非法，须为 11 位中国大陆手机号"):
        super().__init__(9201, message)


class PhoneAlreadyBoundError(BusinessError):
    """9202 手机号已被其他账号绑定（409）。"""

    def __init__(self, message="手机号已被其他账号绑定"):
        super().__init__(9202, message)


class SmsCodeTooFrequentError(BusinessError):
    """9203 验证码发送过于频繁（429）。"""

    def __init__(self, message="验证码发送过于频繁，请稍后再试"):
        super().__init__(9203, message)


class SmsCodeInvalidError(BusinessError):
    """9204 验证码错误或已使用（400）。"""

    def __init__(self, message="验证码错误或已使用"):
        super().__init__(9204, message)


class SmsCodeExpiredError(BusinessError):
    """9205 验证码已过期（400）。"""

    def __init__(self, message="验证码已过期，请重新获取"):
        super().__init__(9205, message)


class PhoneNotBoundError(BusinessError):
    """9206 手机号未绑定任何账号（404）。"""

    def __init__(self, message="该手机号未绑定账号"):
        super().__init__(9206, message)


class ForceChangeRequiredError(BusinessError):
    """9207 企业负责人首次登录须先修改账号与密码（403）。"""

    def __init__(self, message="首次登录须先修改账号名称与密码"):
        super().__init__(9207, message)


class ForceChangeNotAllowedError(BusinessError):
    """9208 当前账号无需或不允许执行首次登录强制修改（400）。"""

    def __init__(self, message="当前账号无需执行首次登录信息修改"):
        super().__init__(9208, message)


class NoIdleVehicleError(BusinessError):
    """3014 本企业暂无空闲车辆，禁止强行分配出库（409）。"""

    def __init__(self, message="本企业暂无空闲车辆，无法分配出库，请先完成在运批次签收或新增车辆"):
        super().__init__(3014, message)


class VehicleOccupiedError(BusinessError):
    """3015 车辆非空闲或已绑定在运批次，同一车辆同一时间只能绑定一个在运批次（409）。"""

    def __init__(self, message="所选车辆非空闲或已绑定在运批次，请重新选择空闲车辆"):
        super().__init__(3015, message)


class SignOffNotAllowedError(BusinessError):
    """3016 签收条件不满足：批次非转运中或无在运车辆绑定（422）。"""

    def __init__(self, message="当前批次不满足签收条件，仅转运中且已分配车辆的批次可签收"):
        super().__init__(3016, message)


class VehicleAdjustmentNotFoundError(BusinessError):
    """3018 调节申请单不存在或不属于本企业（404）。"""

    def __init__(self, message="车辆温湿度调节申请不存在或不属于当前企业"):
        super().__init__(3018, message)


class VehicleAdjustmentExistsError(BusinessError):
    """3019 同一车辆已有未完成的温湿度调节申请（409）。"""

    def __init__(self, message="该车辆已有调节中的温湿度申请，请勿重复提交"):
        super().__init__(3019, message)
