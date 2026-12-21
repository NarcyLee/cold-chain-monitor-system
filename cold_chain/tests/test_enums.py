"""枚举定义单元测试。

覆盖：
1. 每个枚举成员取值与 ``common.constants`` 完全一致，防止两处漂移；
2. ``str`` / ``int`` 混入枚举与等值基础类型可直接比较，保证与旧逻辑兼容；
3. 滞环判定枚举三分支齐全（NONE / TRIGGER / RELEASE）。
"""

import pytest

from common import constants as const
from common.enums import (
    AlarmState,
    AlarmStatus,
    AlarmType,
    BatchStatus,
    EnvSource,
    HysteresisDecision,
    QualityResult,
    Role,
    TransferType,
    UserStatus,
)

# (枚举类, {成员名: 期望取值})，期望取值全部引用 constants，不重复写字面量
_ENUM_EXPECTATIONS = [
    (
        Role,
        {
            "ADMIN": const.ROLE_ADMIN,
            "OPERATOR": const.ROLE_OPERATOR,
            "INSPECTOR": const.ROLE_INSPECTOR,
        },
    ),
    (
        UserStatus,
        {"ENABLED": const.STATUS_USER_ENABLED, "DISABLED": const.STATUS_USER_DISABLED},
    ),
    (AlarmType, {"TEMP": const.ALARM_TYPE_TEMP, "HUMIDITY": const.ALARM_TYPE_HUMIDITY}),
    (
        AlarmStatus,
        {
            "PENDING": const.ALARM_STATUS_PENDING,
            "CONFIRMED": const.ALARM_STATUS_CONFIRMED,
        },
    ),
    (AlarmState, {"NORMAL": const.STATE_NORMAL, "ALARM": const.STATE_ALARM}),
    (
        HysteresisDecision,
        {
            "NONE": const.DECISION_NONE,
            "TRIGGER": const.DECISION_TRIGGER,
            "RELEASE": const.DECISION_RELEASE,
        },
    ),
    (
        BatchStatus,
        {
            "NEW": const.BATCH_STATUS_NEW,
            "IN_STORAGE": const.BATCH_STATUS_IN_STORAGE,
            "IN_TRANSIT": const.BATCH_STATUS_IN_TRANSIT,
        },
    ),
    (
        TransferType,
        {"INBOUND": const.TRANSFER_INBOUND, "OUTBOUND": const.TRANSFER_OUTBOUND},
    ),
    (QualityResult, {"PASS": const.RESULT_PASS, "FAIL": const.RESULT_FAIL}),
    (EnvSource, {"SIMULATE": const.SOURCE_SIMULATE, "SENSOR": const.SOURCE_SENSOR}),
]


@pytest.mark.parametrize("enum_cls,expected", _ENUM_EXPECTATIONS)
def test_enum_values_match_constants(enum_cls, expected):
    """枚举取值须与 constants 完全一致，成员集合也须一致。"""
    actual = {member.name: member.value for member in enum_cls}
    assert actual == expected


@pytest.mark.parametrize("enum_cls,_expected", _ENUM_EXPECTATIONS)
def test_enum_member_equals_raw_value(enum_cls, _expected):
    """每个枚举成员与其原始取值可直接相等比较（兼容字符串常量写法）。"""
    for member in enum_cls:
        assert member == member.value


def test_hysteresis_decision_three_branches():
    """滞环判定必须恰好三个分支，且按 NONE / TRIGGER / RELEASE 命名。"""
    assert [m.name for m in HysteresisDecision] == ["NONE", "TRIGGER", "RELEASE"]
    assert HysteresisDecision.TRIGGER.value == "TRIGGER"
    assert HysteresisDecision.NONE.value == "NONE"
    assert HysteresisDecision.RELEASE.value == "RELEASE"
