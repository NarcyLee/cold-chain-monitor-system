"""滞环告警服务：温度、湿度两套独立继电滞环判定，阈值取自档案表。"""

import logging

from common.constants import (
    ALARM_STATUS_PENDING,
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    EPSILON,
)
from common.enums import AlarmState, AlarmStatus, AlarmType, HysteresisDecision
from common.exception import (
    AlarmAlreadyConfirmedError,
    InvalidAlarmTypeError,
    ThresholdConfigError,
)
from common.validators import require_one_of
from dto.alarm_dto import AlarmConfirmDTO
from model import alert_model
from service import notification_service, threshold_service
from service.log_service import write_log

# 状态机：(batch_no, alarm_type) -> NORMAL / ALARM，重启后按最近告警记录初始化
_alarm_states = {}


def _push_alarm_notification(alarm_record):
    """告警落库后同步推送站内通知。

    通知属于辅助能力，失败只记系统日志，不影响告警写入主流程，
    避免因通知表异常导致监测数据无法留痕。
    """
    try:
        notification_service.push_alarm_notification(alarm_record)
    except Exception:  # noqa: BLE001 - 通知失败不得阻断告警主流程
        logging.getLogger(__name__).exception(
            "站内通知生成失败：batch=%s", alarm_record.get("batch_no")
        )


def load_profile_for_batch(batch_no):
    """按三级优先级读批次生效阈值：批次覆盖 → 品类模板 → 档案兜底。

    档案兜底仍为仓储段冷库 / 转运段车辆，不硬编码；阈值关系校验由
    threshold_service 与 evaluate_hysteresis 共同保证。
    """
    return threshold_service.resolve_thresholds(batch_no)


def evaluate_hysteresis(x, upper, lower, current_state, alarm_type, batch_no):
    """五分支判定，返回 (decision, alarm_record)。

    正常态 x > H 触发；告警态 x <= L 解除；L < x <= H 维持告警。
    浮点比较以 epsilon 辅助相等边界判断。返回值 decision 为 HysteresisDecision
    枚举（str 混入，与字符串常量按值比较一致），不返回布尔值。
    """
    if upper - lower <= EPSILON:
        raise ThresholdConfigError()

    if current_state == AlarmState.NORMAL:
        if x > upper + EPSILON:
            alarm_record = {
                "batch_no": batch_no,
                "alarm_type": alarm_type,
                "trigger_value": x,
                "threshold": upper,
                "status": ALARM_STATUS_PENDING,
            }
            alert_model.insert_alarm(alarm_record)
            _push_alarm_notification(alarm_record)
            return HysteresisDecision.TRIGGER, alarm_record
        return HysteresisDecision.NONE, None

    # 当前处于告警态
    if x > upper + EPSILON:
        return HysteresisDecision.NONE, None  # 持续越限，不重复新增
    if x > lower + EPSILON:
        return HysteresisDecision.NONE, None  # 滞环区，维持告警
    return HysteresisDecision.RELEASE, None  # 回落至 L 及以下，仅改状态机


def process_env_data(batch_no, temperature, humidity, recorded_at):
    """温度、湿度各运行一套独立判定，互不干扰。"""
    profile = load_profile_for_batch(batch_no)

    temp_result = evaluate_hysteresis(
        temperature,
        profile["temp_upper"],
        profile["temp_lower"],
        _alarm_states.get((batch_no, ALARM_TYPE_TEMP), AlarmState.NORMAL),
        ALARM_TYPE_TEMP,
        batch_no,
    )
    humidity_result = evaluate_hysteresis(
        humidity,
        profile["humidity_upper"],
        profile["humidity_lower"],
        _alarm_states.get((batch_no, ALARM_TYPE_HUMIDITY), AlarmState.NORMAL),
        ALARM_TYPE_HUMIDITY,
        batch_no,
    )

    for alarm_type, result in (
        (ALARM_TYPE_TEMP, temp_result),
        (ALARM_TYPE_HUMIDITY, humidity_result),
    ):
        if result[0] == HysteresisDecision.TRIGGER:
            _alarm_states[(batch_no, alarm_type)] = AlarmState.ALARM
        elif result[0] == HysteresisDecision.RELEASE:
            _alarm_states[(batch_no, alarm_type)] = AlarmState.NORMAL

    return {"temp": temp_result, "humidity": humidity_result}


def confirm_alarm(alarm_id, operator, remark=""):
    """原子确认：受影响行数为 0 表示已被确认，抛 4004。"""
    dto = AlarmConfirmDTO.from_dict({"alarm_id": alarm_id, "remark": remark})
    affected = alert_model.confirm_alarm(dto.alarm_id, operator)
    if affected == 0:
        raise AlarmAlreadyConfirmedError()
    write_log(
        operator,
        "confirm_alarm",
        f"alarm_id={dto.alarm_id}; remark={dto.remark or ''}",
        "",
    )
    return alert_model.get_alarm_by_id(dto.alarm_id)


def _validate_alarm_filters(filters):
    """告警筛选参数校验：类型非法抛 4005，状态非法抛 1001。"""
    if not filters:
        return
    alarm_type = filters.get("alarm_type")
    if alarm_type:
        require_one_of(
            alarm_type,
            "告警类型",
            [AlarmType.TEMP, AlarmType.HUMIDITY],
            error_factory=InvalidAlarmTypeError,
        )
    status = filters.get("status")
    if status:
        require_one_of(status, "告警状态", [AlarmStatus.PENDING, AlarmStatus.CONFIRMED])


def list_alarms(filters, page, page_size):
    """按状态、批次、告警类型筛选（入参取值先行校验）。"""
    _validate_alarm_filters(filters)
    return alert_model.list_alarms(filters, page, page_size)


def list_alarms_total(filters):
    """告警总数，供分页控件使用。"""
    return alert_model.list_alarms_total(filters)
