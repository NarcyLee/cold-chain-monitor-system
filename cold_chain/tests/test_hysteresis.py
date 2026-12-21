"""滞环告警单元测试（对齐 docs/test.md 表 4：TC-U01～TC-U11）。

覆盖：
1. 温度 / 湿度各五分支判定（TC-U01～U09）。
2. 温湿度两套状态机独立判定、互不干扰。
3. epsilon 临界边界（x 落在 H+ε、L±ε 附近的边界行为）。
4. 非法阈值组返回 3003（TC-U10）。
5. 告警触发后同步推送站内通知，持续越限与解除不重复推送。

断言口径：decision 必须按 NONE / TRIGGER / RELEASE 枚举比对，禁止布尔判断。
隔离手段：monkeypatch 替换 alert_model.insert_alarm，避免任何数据库写入。
"""

import pytest
from conftest import HUMIDITY_LOWER, HUMIDITY_UPPER, TEMP_LOWER, TEMP_UPPER

from common.constants import (
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    DECISION_NONE,
    DECISION_RELEASE,
    DECISION_TRIGGER,
    EPSILON,
    STATE_ALARM,
    STATE_NORMAL,
)
from common.exception import ThresholdConfigError
from service import monitor_service

# 触发判定会调用 alert_model.insert_alarm 写库，测试中统一替换为记录调用
_inserted_alarms = []

# 触发后同步推送站内通知，测试中拦截，避免访问用户表与通知表
_pushed_notifications = []


@pytest.fixture(autouse=True)
def stub_alarm_insert(monkeypatch):
    """自动夹具：拦截告警落库，记录告警类型，测试后清空。"""
    _inserted_alarms.clear()
    _pushed_notifications.clear()

    def fake_insert(record):
        _inserted_alarms.append(record)
        return 1

    monkeypatch.setattr("model.alert_model.insert_alarm", fake_insert)
    # monitor_service 在模块内 from model import alert_model，因此上面的替换生效
    return fake_insert


@pytest.fixture(autouse=True)
def stub_notification_push(monkeypatch):
    """拦截站内通知推送，滞环单测只关心判定结果与告警落库。"""
    monkeypatch.setattr(
        "service.notification_service.push_alarm_notification",
        lambda record: _pushed_notifications.append(record) or 1,
    )


@pytest.fixture(autouse=True)
def stub_batch_threshold_lookup(monkeypatch):
    """阈值三级解析会读取批次覆盖与品类模板；单测聚焦档案兜底判定，
    故将批次查询置空（无覆盖、无模板），使解析退化为纯档案阈值。"""
    monkeypatch.setattr("model.batch_model.get_batch_by_no", lambda no: None)


@pytest.fixture(autouse=True)
def clear_state():
    """每个用例前后清空内存状态机，避免用例间状态串扰。"""
    monitor_service._alarm_states.clear()
    yield
    monitor_service._alarm_states.clear()


def decide(x, upper, lower, current_state, alarm_type, batch_no):
    """直接调用真实判定函数，返回 decision 枚举，不写库。"""
    decision, _ = monitor_service.evaluate_hysteresis(
        x, upper, lower, current_state, alarm_type, batch_no
    )
    return decision


# ---------------------------------------------------------------------------
# 1. 温度五分支（TC-U01～TC-U05）
# ---------------------------------------------------------------------------
def test_tc_u01_temp_normal_below_upper(temp_profile, batch_no):
    """TC-U01：正常态 x≤H，维持正常 → NONE。"""
    upper, lower = temp_profile
    assert (
        decide(5.00, upper, lower, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no)
        == DECISION_NONE
    )


def test_tc_u02_temp_trigger(temp_profile, batch_no):
    """TC-U02：正常态 x>H，触发 → TRIGGER，并写入 temp 告警。"""
    upper, lower = temp_profile
    assert (
        decide(9.00, upper, lower, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no)
        == DECISION_TRIGGER
    )
    assert _inserted_alarms[-1]["alarm_type"] == ALARM_TYPE_TEMP


def test_tc_u03_temp_alarm_keep_when_above_upper(temp_profile, batch_no):
    """TC-U03：告警态 x>H，持续越限不重复新增 → NONE。"""
    upper, lower = temp_profile
    before = len(_inserted_alarms)
    assert (
        decide(9.00, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
        == DECISION_NONE
    )
    assert len(_inserted_alarms) == before


def test_tc_u04_temp_alarm_keep_in_hysteresis(temp_profile, batch_no):
    """TC-U04：告警态 L<x≤H 滞环区，维持告警 → NONE。"""
    upper, lower = temp_profile
    assert (
        decide(7.00, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
        == DECISION_NONE
    )


def test_tc_u05_temp_release(temp_profile, batch_no):
    """TC-U05：告警态 x≤L，回落解除 → RELEASE。"""
    upper, lower = temp_profile
    assert (
        decide(5.00, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
        == DECISION_RELEASE
    )


# ---------------------------------------------------------------------------
# 2. 湿度五分支（TC-U06～TC-U09）
# ---------------------------------------------------------------------------
def test_tc_u06_humidity_normal(humidity_profile, batch_no):
    """TC-U06：湿度正常态未越限 → NONE。"""
    upper, lower = humidity_profile
    assert (
        decide(80.00, upper, lower, STATE_NORMAL, ALARM_TYPE_HUMIDITY, batch_no)
        == DECISION_NONE
    )


def test_tc_u07_humidity_trigger(humidity_profile, batch_no):
    """TC-U07：湿度正常态越上限 → TRIGGER，写入 humidity 告警。"""
    upper, lower = humidity_profile
    assert (
        decide(86.00, upper, lower, STATE_NORMAL, ALARM_TYPE_HUMIDITY, batch_no)
        == DECISION_TRIGGER
    )
    assert _inserted_alarms[-1]["alarm_type"] == ALARM_TYPE_HUMIDITY


def test_tc_u08_humidity_keep_in_hysteresis(humidity_profile, batch_no):
    """TC-U08：湿度告警态滞环区 → NONE。"""
    upper, lower = humidity_profile
    assert (
        decide(83.00, upper, lower, STATE_ALARM, ALARM_TYPE_HUMIDITY, batch_no)
        == DECISION_NONE
    )


def test_tc_u09_humidity_release_at_lower(humidity_profile, batch_no):
    """TC-U09：湿度告警态 x==L，解除 → RELEASE。"""
    upper, lower = humidity_profile
    assert (
        decide(80.00, upper, lower, STATE_ALARM, ALARM_TYPE_HUMIDITY, batch_no)
        == DECISION_RELEASE
    )


# ---------------------------------------------------------------------------
# 3. epsilon 临界边界（TC-U11 相关，浮点比较容差）
# ---------------------------------------------------------------------------
def test_epsilon_boundary_at_upper(temp_profile, batch_no):
    """临界：x == H+ε 时不触发（条件为 x > H+ε），x == H+2ε 触发。"""
    upper, lower = temp_profile
    assert (
        decide(upper + EPSILON, upper, lower, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no)
        == DECISION_NONE
    )
    assert (
        decide(
            upper + 2 * EPSILON, upper, lower, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no
        )
        == DECISION_TRIGGER
    )


def test_epsilon_boundary_at_lower(temp_profile, batch_no):
    """临界：告警态 x > L+ε 维持；x == L+ε 与 x == L 均解除。

    源码判定为 `if x > lower + EPSILON: return NONE`，即严格大于 L+ε 才维持，
    等于 L+ε 时落入解除分支，故此处断言 RELEASE。
    """
    upper, lower = temp_profile
    assert (
        decide(
            lower + 2 * EPSILON, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no
        )
        == DECISION_NONE
    )
    assert (
        decide(lower + EPSILON, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
        == DECISION_RELEASE
    )
    assert (
        decide(lower, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
        == DECISION_RELEASE
    )


# ---------------------------------------------------------------------------
# 4. 温湿度独立判定
# ---------------------------------------------------------------------------
def test_temp_and_humidity_independent(monkeypatch, batch_no):
    """温度越限触发 temp 告警，湿度正常不触发，两套判定互不干扰。"""
    profile = {
        "temp_upper": TEMP_UPPER,
        "temp_lower": TEMP_LOWER,
        "humidity_upper": HUMIDITY_UPPER,
        "humidity_lower": HUMIDITY_LOWER,
    }
    monkeypatch.setattr("model.archive_model.get_archive_profile", lambda b: profile)

    # 温度 9.00（越限）触发，湿度 80.00（正常）不触发
    result = monitor_service.process_env_data(
        batch_no, 9.00, 80.00, "2026-12-07 10:00:00"
    )

    assert result["temp"][0] == DECISION_TRIGGER
    assert result["humidity"][0] == DECISION_NONE
    # 仅产生一条 temp 告警
    assert len(_inserted_alarms) == 1
    assert _inserted_alarms[0]["alarm_type"] == ALARM_TYPE_TEMP
    # 状态机：温度进入告警，湿度保持正常
    assert monitor_service._alarm_states[(batch_no, ALARM_TYPE_TEMP)] == STATE_ALARM
    assert (batch_no, ALARM_TYPE_HUMIDITY) not in monitor_service._alarm_states


# ---------------------------------------------------------------------------
# 5. 告警触发联动站内通知
# ---------------------------------------------------------------------------
def test_trigger_pushes_notification(temp_profile, batch_no):
    """告警触发后推送一次站内通知；持续越限与解除均不重复推送。"""
    upper, lower = temp_profile
    decide(9.00, upper, lower, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no)
    assert len(_pushed_notifications) == 1
    assert _pushed_notifications[0]["batch_no"] == batch_no

    decide(9.00, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
    decide(lower, upper, lower, STATE_ALARM, ALARM_TYPE_TEMP, batch_no)
    assert len(_pushed_notifications) == 1


# ---------------------------------------------------------------------------
# 6. 非法阈值组（TC-U10）
# ---------------------------------------------------------------------------
def test_tc_u10_invalid_threshold(temp_profile, batch_no):
    """TC-U10：H ≤ L 配置非法 → 抛 3003 ThresholdConfigError。"""
    from common.exception import HTTP_STATUS_MAP

    with pytest.raises(ThresholdConfigError) as exc_info:
        decide(9.00, 6.00, 8.00, STATE_NORMAL, ALARM_TYPE_TEMP, batch_no)

    assert exc_info.value.code == 3003
    assert exc_info.value.http_status == HTTP_STATUS_MAP[3003]
