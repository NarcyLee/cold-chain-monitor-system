"""模拟短信验证码服务（FR-24）：课设内部模拟验证码生成、发送频率限制与一次性校验。

设计说明：
1. 不接入任何真实第三方短信通道；验证码生成后随响应返回 dev_code 供课设演示与前端提示，
   同时落库 t_sms_code 以便按「手机号 + 场景」做有效期与一次性校验；
2. 验证码 6 位数字、默认 5 分钟有效、一次使用即置 used=1；
3. 同一手机号 SMS_SEND_INTERVAL_SECONDS 秒内只允许发送一次（9203），防止刷码；
4. 场景绑定（login / reset_password / bind_phone），不同场景验证码不可混用。
"""

import datetime
import secrets

from common.constants import (
    SMS_CODE_LENGTH,
    SMS_CODE_TTL_MINUTES,
    SMS_SEND_INTERVAL_SECONDS,
)
from common.exception import (
    SmsCodeExpiredError,
    SmsCodeInvalidError,
    SmsCodeTooFrequentError,
)
from dto.sms_auth_dto import SmsCodeSendDTO
from model import sms_code_model
from service.log_service import write_log

_TIME_FMT = "%Y-%m-%d %H:%M:%S"


def _now():
    return datetime.datetime.now()


def _generate_code():
    """生成 6 位数字验证码（首位允许 0，固定长度）。"""
    upper = 10**SMS_CODE_LENGTH
    return "%06d" % secrets.randbelow(upper)


def send_code(data, ip):
    """发送模拟验证码：入参校验 → 发送频率限制 → 生成并落库 → 返回验证码供演示。"""
    dto = SmsCodeSendDTO.from_dict(data)
    now = _now()
    since = (now - datetime.timedelta(seconds=SMS_SEND_INTERVAL_SECONDS)).strftime(
        _TIME_FMT
    )
    if sms_code_model.count_recent_codes(dto.phone, since) > 0:
        raise SmsCodeTooFrequentError()

    code = _generate_code()
    expires_at = (now + datetime.timedelta(minutes=SMS_CODE_TTL_MINUTES)).strftime(
        _TIME_FMT
    )
    sms_code_model.insert_code(
        {
            "phone": dto.phone,
            "code": code,
            "scene": dto.scene,
            "expires_at": expires_at,
            "used": 0,
        }
    )
    write_log(dto.phone, "sms_code_send", dto.scene, ip)
    # 课设模拟服务：响应返回验证码，前端据此提示演示用户，不接入真实短信
    return {
        "phone": dto.phone,
        "scene": dto.scene,
        "expires_in": SMS_CODE_TTL_MINUTES * 60,
        "dev_code": code,
    }


def verify_code(phone, code, scene):
    """校验指定手机号与场景的最新验证码：有效期、一次性消耗、场景隔离。

    验证码不存在/已使用/不匹配均统一抛 9204，过期抛 9205。
    """
    record = sms_code_model.get_latest_code(phone, scene)
    if not record or record.get("used"):
        raise SmsCodeInvalidError()
    expires_at = record.get("expires_at")
    if expires_at is not None and str(expires_at)[:19] < _now().strftime(_TIME_FMT):
        raise SmsCodeExpiredError()
    if str(record.get("code")) != str(code):
        raise SmsCodeInvalidError()
    if sms_code_model.mark_code_used(record["id"]) == 0:
        raise SmsCodeInvalidError()
    return True
