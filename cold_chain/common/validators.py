"""通用参数校验器：统一校验口径与错误反馈，供 DTO 与服务层复用。

设计原则：
1. 每类校验只实现一次，避免各模块重复书写 if 判断、提示语不一致；
2. 默认失败抛 ``ValidationError``（1001，参数校验类）；对结论、类型等有专门
   错误码的场景，允许通过 ``error_factory`` 传入对应异常（如 5002、4005）；
3. 本模块只做"取值合法性"判断，不决定业务规则（阈值关系、备注强制等仍由
   业务规则层负责），保持分层职责清晰。
"""

import re

from common.constants import EPSILON
from common.exception import InvalidPhoneError, ValidationError

# 账号：字母开头，允许字母数字下划线，长度 3~32
_USERNAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,31}$")

# 中国大陆手机号：1 开头，第二位 3~9，共 11 位数字
_PHONE_PATTERN = re.compile(r"^1[3-9][0-9]{9}$")

# 6 位数字模拟验证码
_SMS_CODE_PATTERN = re.compile(r"^[0-9]{6}$")

# 数值转换失败统一的提示，避免重复字符串
_NUMBER_TYPES = (int, float)


def require_not_blank(value, field):
    """必填文本校验：None 或仅含空白视为缺失，返回去除首尾空白后的文本。"""
    if value is None:
        raise ValidationError(f"{field}不能为空")
    text = value.strip() if isinstance(value, str) else str(value).strip()
    if not text:
        raise ValidationError(f"{field}不能为空")
    return text


def require_length(value, field, min_len=1, max_len=None):
    """文本长度校验：过短或超长抛 1001，返回去空白后的文本。"""
    text = require_not_blank(value, field)
    if len(text) < min_len:
        raise ValidationError(f"{field}长度不能小于 {min_len}")
    if max_len is not None and len(text) > max_len:
        raise ValidationError(f"{field}长度不能超过 {max_len}")
    return text


def require_one_of(value, field, allowed, error_factory=None):
    """取值必须落在允许集合内，非法时抛指定异常或默认 1001，返回原值。

    ``allowed`` 可传字符串或枚举成员列表；因枚举为 ``str`` 混入类型，字符串值与
    枚举成员可直接比较，故调用方既可传 ``["pass", "fail"]`` 也可传枚举列表。
    """
    if value not in allowed:
        if error_factory is not None:
            raise error_factory()
        raise ValidationError(f"{field}取值非法")
    return value


def require_number(value, field):
    """数值校验：接受 int / float 或可转数值的字符串，返回 float；非法抛 1001。"""
    if isinstance(value, bool):
        raise ValidationError(f"{field}必须为数值")
    if isinstance(value, _NUMBER_TYPES):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field}必须为数值")


def require_positive_int(value, field):
    """正整数校验（如主键、车辆编号），返回 int；非正整数抛 1001。"""
    if isinstance(value, bool):
        raise ValidationError(f"{field}必须为正整数")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field}必须为正整数")
    if number <= 0:
        raise ValidationError(f"{field}必须为正整数")
    # 浮点如 3.5 转 int 会截断，需回判是否与原值一致
    if isinstance(value, float) and abs(value - number) > EPSILON:
        raise ValidationError(f"{field}必须为正整数")
    return number


def optional_number(value, field):
    """可空数值校验：None / 空串返回 None，其余按 require_number 处理。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return require_number(value, field)


def optional_positive_int(value, field):
    """可空正整数校验：None / 空串返回 None，其余按 require_positive_int 处理。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return require_positive_int(value, field)


def optional_text(value, max_len=None):
    """可选文本归一：None 或纯空白返回 None，否则返回去空白文本（可限长）。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if max_len is not None and len(text) > max_len:
        raise ValidationError(f"文本长度不能超过 {max_len}")
    return text


def validate_username(username):
    """账号格式校验：字母开头，仅含字母数字下划线，长度 3~32。"""
    text = require_not_blank(username, "账号")
    if not _USERNAME_PATTERN.match(text):
        raise ValidationError("账号须以字母开头，仅含字母、数字、下划线，长度 3~32")
    return text


def validate_phone(phone):
    """手机号格式校验：11 位中国大陆手机号，空值或格式非法均抛 9201。"""
    text = "" if phone is None else str(phone).strip()
    if not _PHONE_PATTERN.match(text):
        raise InvalidPhoneError()
    return text


def validate_sms_code(code):
    """模拟验证码格式校验：6 位数字，非法抛 1001。"""
    text = require_not_blank(code, "验证码")
    if not _SMS_CODE_PATTERN.match(text):
        raise ValidationError("验证码须为 6 位数字")
    return text
