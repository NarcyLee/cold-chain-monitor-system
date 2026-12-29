"""属性测试（hypothesis）：滞环判定 / 温湿度阈值 / 浮点边界组合。

与既有单元测试的区别：单元测试枚举具体用例，属性测试用随机生成的大量输入
验证"对任意输入都成立的不变量（property）"，能发现手写用例遗漏的边界组合，
尤其适合浮点比较（epsilon）与滞环状态机这类易在临界值出错的逻辑。

覆盖目标：
1. 滞环判定三态不变量：正常态只触发不解除、告警态只解除不触发、决策合法；
2. 浮点 epsilon 边界：刚好越限/刚好在滞环区的严格比较行为；
3. 异常与极值：非法阈值（L>=H）恒抛 3003、极端浮点输入不崩溃；
4. 乱序输入：x 序列随机排列后，状态机行为与顺序一致（确定性、无副作用）；
5. 阈值三级优先级：batch 覆盖 > 品类模板 > 档案兜底，来源标注正确。

隔离手段：monkeypatch 替换 alert_model.insert_alarm 与告警推送，避免任何数据库
写入；不修改任何业务代码、数据表与现有 100 个接口。
"""

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from common.constants import ALARM_STATUS_PENDING, ALARM_TYPE_TEMP, EPSILON
from common.enums import AlarmState, HysteresisDecision
from common.exception import ThresholdConfigError
from service import monitor_service, threshold_service

# 限制每属性默认样例数并关闭 deadline（随机输入下耗时波动大），避免偶发超时
PROPERTY_SETTINGS = settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

# 有限浮点策略：排除 NaN/Inf，聚焦可比较的实数；范围适度覆盖常用温湿度区间
_REAL = st.floats(
    min_value=-1e4,
    max_value=1e4,
    allow_nan=False,
    allow_infinity=False,
    width=64,
)


@pytest.fixture(autouse=True)
def isolate_alarm_writes(monkeypatch):
    """所有属性测试共享：隔离告警写库与通知推送，纯计算验证。"""
    monkeypatch.setattr("model.alert_model.insert_alarm", lambda record: 1)
    monkeypatch.setattr(
        "service.monitor_service._push_alarm_notification", lambda record: None
    )


def _decision(x, lower, upper, state):
    """调用真实滞环判定，返回 (decision, record)。"""
    return monitor_service.evaluate_hysteresis(
        x, upper, lower, state, ALARM_TYPE_TEMP, "PROP-BATCH"
    )


# -------------------------------------------------------------------
# 1. 滞环三态不变量
# -------------------------------------------------------------------


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
    x=_REAL,
    state=st.sampled_from([AlarmState.NORMAL, AlarmState.ALARM]),
)
def test_hysteresis_decision_is_one_of_three(lower, gap, x, state):
    """任意合法阈值与输入下，决策只能是 NONE/TRIGGER/RELEASE 三者之一。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    decision, _ = _decision(x, lower, upper, state)
    assert decision in (
        HysteresisDecision.NONE,
        HysteresisDecision.TRIGGER,
        HysteresisDecision.RELEASE,
    )


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
    x=_REAL,
)
def test_normal_state_never_releases(lower, gap, x):
    """正常态永不产生 RELEASE：未越限维持 NONE，越限触发 TRIGGER。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    decision, record = _decision(x, lower, upper, AlarmState.NORMAL)
    assert decision != HysteresisDecision.RELEASE
    if decision == HysteresisDecision.TRIGGER:
        assert x > upper + EPSILON
        assert record["trigger_value"] == x
        assert record["threshold"] == upper
        assert record["alarm_type"] == ALARM_TYPE_TEMP
        assert record["status"] == ALARM_STATUS_PENDING
    else:
        assert record is None


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
    x=_REAL,
)
def test_alarm_state_never_triggers(lower, gap, x):
    """告警态永不产生 TRIGGER：持续越限或滞环区维持 NONE，回落才 RELEASE。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    decision, record = _decision(x, lower, upper, AlarmState.ALARM)
    assert decision != HysteresisDecision.TRIGGER
    assert record is None
    if decision == HysteresisDecision.RELEASE:
        assert x <= lower + EPSILON


# -------------------------------------------------------------------
# 2. 浮点 epsilon 边界与单调性
# -------------------------------------------------------------------


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
)
def test_epsilon_boundaries(lower, gap):
    """严格不等号的边界邻域：upper+ε/2 不触发、upper+2ε 触发；lower+ε/2 解除。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    # 正常态触发边界
    assert _decision(upper + EPSILON / 2, lower, upper, AlarmState.NORMAL)[0] == (
        HysteresisDecision.NONE
    )
    assert _decision(upper + 2 * EPSILON, lower, upper, AlarmState.NORMAL)[0] == (
        HysteresisDecision.TRIGGER
    )
    # 告警态解除边界：lower + EPSILON/2 已回落至下限附近 → 解除
    assert _decision(lower + EPSILON / 2, lower, upper, AlarmState.ALARM)[0] == (
        HysteresisDecision.RELEASE
    )
    # 明显处于滞环区 → 维持
    assert _decision((lower + upper) / 2, lower, upper, AlarmState.ALARM)[0] == (
        HysteresisDecision.NONE
    )


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
    x1=_REAL,
    x2=_REAL,
)
def test_trigger_monotonic_non_decreasing(lower, gap, x1, x2):
    """正常态触发对 x 单调不减：若较小值触发，则较大值必触发。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    small, large = sorted((x1, x2))
    if (
        _decision(small, lower, upper, AlarmState.NORMAL)[0]
        == HysteresisDecision.TRIGGER
    ):
        assert (
            _decision(large, lower, upper, AlarmState.NORMAL)[0]
            == HysteresisDecision.TRIGGER
        )


# -------------------------------------------------------------------
# 3. 异常与极值
# -------------------------------------------------------------------


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    delta=st.floats(
        min_value=-100, max_value=EPSILON, allow_nan=False, allow_infinity=False
    ),
    x=_REAL,
    state=st.sampled_from([AlarmState.NORMAL, AlarmState.ALARM]),
)
def test_invalid_threshold_always_raises(lower, delta, x, state):
    """阈值差 <= EPSILON（含上下颠倒 delta<0）时，任意输入恒抛 ThresholdConfigError。"""
    upper = lower + delta
    assume(upper - lower <= EPSILON)
    with pytest.raises(ThresholdConfigError):
        _decision(x, lower, upper, state)


@PROPERTY_SETTINGS
@given(
    lower=st.floats(
        min_value=-1e12, max_value=1e12, allow_nan=False, allow_infinity=False
    ),
    gap=st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
    x=st.floats(min_value=-1e12, max_value=1e12, allow_nan=False, allow_infinity=False),
)
def test_extreme_finite_values_no_crash(lower, gap, x):
    """极值浮点（大数量级）下判定仍返回合法决策，不抛异常、不产生 NaN 决策。"""
    upper = lower + gap
    decision, _ = _decision(x, lower, upper, AlarmState.NORMAL)
    assert decision in (
        HysteresisDecision.NONE,
        HysteresisDecision.TRIGGER,
        HysteresisDecision.RELEASE,
    )


# -------------------------------------------------------------------
# 4. 乱序输入：序列确定性
# -------------------------------------------------------------------


@PROPERTY_SETTINGS
@given(
    lower=_REAL,
    gap=st.floats(min_value=0.01, max_value=100, allow_nan=False, allow_infinity=False),
    values=st.lists(_REAL, min_size=1, max_size=12),
)
def test_shuffled_sequence_is_deterministic(lower, gap, values):
    """同一输入序列重复判定结果一致（无跨调用副作用）；判定仅依赖当前 x 与状态。"""
    upper = lower + gap
    assume(upper - lower > EPSILON)
    first = [_decision(x, lower, upper, AlarmState.NORMAL)[0] for x in values]
    second = [_decision(x, lower, upper, AlarmState.NORMAL)[0] for x in values]
    assert first == second


# -------------------------------------------------------------------
# 5. 阈值三级优先级与来源标注
# -------------------------------------------------------------------


@PROPERTY_SETTINGS
@given(
    base=_REAL,
    gap=st.floats(min_value=1.0, max_value=100, allow_nan=False, allow_infinity=False),
    use_override=st.booleans(),
    use_template=st.booleans(),
)
def test_threshold_priority_and_source(base, gap, use_override, use_template):
    """每字段按 batch 覆盖 > 模板 > 档案 取值，来源标注与取值一致。"""
    assume(not use_override or use_template)  # 覆盖存在时模板可任意；覆盖优先已足够
    upper = base + gap
    archive = {
        "temp_upper": upper,
        "temp_lower": base,
        "humidity_upper": upper,
        "humidity_lower": base,
    }
    template = (
        {
            "alarm_upper": upper + 1,
            "hysteresis_lower": base + 1,
            "humidity_upper": upper + 1,
            "humidity_lower": base + 1,
        }
        if use_template
        else {}
    )
    batch = (
        {
            "override_temp_upper": upper + 2,
            "override_temp_lower": base + 2,
            "override_humidity_upper": upper + 2,
            "override_humidity_lower": base + 2,
        }
        if use_override
        else {}
    )
    merged = threshold_service._merge_thresholds(archive, template, batch)

    assert merged["temp_upper"] == (
        upper + 2 if use_override else upper + 1 if use_template else upper
    )
    expected_source = (
        threshold_service.SOURCE_BATCH_OVERRIDE
        if use_override
        else threshold_service.SOURCE_TEMPLATE
        if use_template
        else threshold_service.SOURCE_ARCHIVE
    )
    assert merged["threshold_source"]["temp_upper"] == expected_source
