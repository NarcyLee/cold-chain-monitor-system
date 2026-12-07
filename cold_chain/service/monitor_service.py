"""滞环告警服务：温度、湿度两套独立继电滞环判定，阈值取自档案表。"""

from common.constants import (
    ALARM_STATUS_PENDING,
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    DECISION_NONE,
    DECISION_RELEASE,
    DECISION_TRIGGER,
    EPSILON,
    STATE_ALARM,
    STATE_NORMAL,
)
from common.exception import AlarmAlreadyConfirmedError, ThresholdConfigError
from model import alert_model, archive_model
from service.log_service import write_log

# 状态机：(batch_no, alarm_type) -> NORMAL / ALARM，重启后按最近告警记录初始化
_alarm_states = {}


def load_profile_for_batch(batch_no):
    """按批次阶段读档案表阈值：仓储段冷库、转运段车辆，不硬编码。"""
    return archive_model.get_archive_profile(batch_no)


def evaluate_hysteresis(x, upper, lower, current_state, alarm_type, batch_no):
    """五分支判定，返回 (decision, alarm_record)。

    正常态 x > H 触发；告警态 x <= L 解除；L < x <= H 维持告警。
    浮点比较以 epsilon 辅助相等边界判断。
    """
    if upper - lower <= EPSILON:
        raise ThresholdConfigError()

    if current_state == STATE_NORMAL:
        if x > upper + EPSILON:
            alarm_record = {
                "batch_no": batch_no,
                "alarm_type": alarm_type,
                "trigger_value": x,
                "threshold": upper,
                "status": ALARM_STATUS_PENDING,
            }
            alert_model.insert_alarm(alarm_record)
            return DECISION_TRIGGER, alarm_record
        return DECISION_NONE, None

    # 当前处于告警态
    if x > upper + EPSILON:
        return DECISION_NONE, None  # 持续越限，不重复新增
    if x > lower + EPSILON:
        return DECISION_NONE, None  # 滞环区，维持告警
    return DECISION_RELEASE, None  # 回落至 L 及以下，仅改状态机


def process_env_data(batch_no, temperature, humidity, recorded_at):
    """温度、湿度各运行一套独立判定，互不干扰。"""
    profile = load_profile_for_batch(batch_no)

    temp_result = evaluate_hysteresis(
        temperature, profile["temp_upper"], profile["temp_lower"],
        _alarm_states.get((batch_no, ALARM_TYPE_TEMP), STATE_NORMAL),
        ALARM_TYPE_TEMP, batch_no)
    humidity_result = evaluate_hysteresis(
        humidity, profile["humidity_upper"], profile["humidity_lower"],
        _alarm_states.get((batch_no, ALARM_TYPE_HUMIDITY), STATE_NORMAL),
        ALARM_TYPE_HUMIDITY, batch_no)

    for alarm_type, result in ((ALARM_TYPE_TEMP, temp_result),
                               (ALARM_TYPE_HUMIDITY, humidity_result)):
        if result[0] == DECISION_TRIGGER:
            _alarm_states[(batch_no, alarm_type)] = STATE_ALARM
        elif result[0] == DECISION_RELEASE:
            _alarm_states[(batch_no, alarm_type)] = STATE_NORMAL

    return {"temp": temp_result, "humidity": humidity_result}


def confirm_alarm(alarm_id, operator, remark=""):
    """原子确认：受影响行数为 0 表示已被确认，抛 4004。"""
    affected = alert_model.confirm_alarm(alarm_id, operator)
    if affected == 0:
        raise AlarmAlreadyConfirmedError()
    write_log(operator, "confirm_alarm", f"alarm_id={alarm_id}; remark={remark}", "")
    return alert_model.get_alarm_by_id(alarm_id)


def list_alarms(filters, page, page_size):
    """按状态、批次、告警类型筛选。"""
    return alert_model.list_alarms(filters, page, page_size)
