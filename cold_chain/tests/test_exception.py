"""统一异常封装单元测试：验证错误码、HTTP 状态映射与响应结构。

覆盖 error_spec.md 表 1 中已建模的全部 28 个业务异常类：
1. 每个异常类的 code 与规范一致；
2. http_status 严格来自统一映射表，不在异常类内自行指定；
3. to_response 输出 {code, message, data: null} 结构。
"""

import pytest

from common.exception import (
    HTTP_STATUS_MAP,
    AccountDisabledError,
    AccountExistsError,
    AccountNotFoundError,
    AccountOrPasswordError,
    AlarmAlreadyConfirmedError,
    AlarmNotFoundError,
    BatchExistsError,
    BatchFlowForbiddenError,
    BatchNotFoundError,
    BatchStatusError,
    BusinessError,
    ColdStorageExistsError,
    ForbiddenError,
    InternalServerError,
    InvalidAlarmTypeError,
    InvalidQualityResultError,
    InvalidRoleError,
    PathNotFoundError,
    QualityCheckNotFoundError,
    QualityRemarkRequiredError,
    QualitySubmitForbiddenError,
    RoleChangeForbiddenError,
    ThresholdConfigError,
    TimeRangeError,
    TraceBatchNotFoundError,
    UnauthorizedError,
    ValidationError,
    VehicleBindingError,
    VehicleExistsError,
)

# (异常类, 期望错误码)，错误码对齐 error_spec.md 表 1
_CASES = [
    (ValidationError, 1001),
    (UnauthorizedError, 1002),
    (ForbiddenError, 1003),
    (PathNotFoundError, 1004),
    (InternalServerError, 1005),
    (AccountOrPasswordError, 2001),
    (AccountDisabledError, 2002),
    (AccountNotFoundError, 2003),
    (AccountExistsError, 2004),
    (RoleChangeForbiddenError, 2005),
    (InvalidRoleError, 2006),
    (ColdStorageExistsError, 3001),
    (VehicleExistsError, 3002),
    (ThresholdConfigError, 3003),
    (BatchExistsError, 3004),
    (BatchNotFoundError, 3005),
    (BatchStatusError, 3006),
    (VehicleBindingError, 3007),
    (BatchFlowForbiddenError, 3008),
    (TimeRangeError, 4002),
    (AlarmNotFoundError, 4003),
    (AlarmAlreadyConfirmedError, 4004),
    (InvalidAlarmTypeError, 4005),
    (QualityRemarkRequiredError, 5001),
    (InvalidQualityResultError, 5002),
    (QualityCheckNotFoundError, 5003),
    (TraceBatchNotFoundError, 5004),
    (QualitySubmitForbiddenError, 5005),
]


@pytest.mark.parametrize("exc_cls,code", _CASES)
def test_exception_code_and_status(exc_cls, code):
    """错误码正确，且 http_status 由统一映射表赋值。"""
    err = exc_cls()
    assert isinstance(err, BusinessError)
    assert err.code == code
    assert err.http_status == HTTP_STATUS_MAP[code]


@pytest.mark.parametrize("exc_cls,_code", _CASES)
def test_exception_response_shape(exc_cls, _code):
    """to_response 输出统一失败结构，data 为 None。"""
    body = exc_cls().to_response()
    assert set(body.keys()) == {"code", "message", "data"}
    assert body["data"] is None
