"""业务枚举定义：为角色、告警、批次、质检、数据来源提供类型安全取值。

设计说明：
1. 枚举取值统一来源于 ``common/constants.py``，不在本模块重复书写字符串，
   保证"单一真源"，避免两处维护导致取值漂移。
2. 采用 ``str`` / ``int`` 混入的 ``Enum``，成员与等值基础类型可直接比较
   （例如 ``Role.ADMIN == "admin"`` 为 True），从而与既有以字符串常量书写的
   判定逻辑和测试断言保持兼容，无需一次性替换全部旧代码。
3. 新增代码优先使用枚举；数据层落库时使用 ``.value`` 取原始值，避免把枚举
   对象直接写库。枚举成员是 ``str`` 子类，JSON 序列化结果等于其取值。
"""

from enum import Enum

from common.constants import (
    ALARM_STATUS_CONFIRMED,
    ALARM_STATUS_PENDING,
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
    DECISION_NONE,
    DECISION_RELEASE,
    DECISION_TRIGGER,
    EQUIPMENT_STATUS_ACTIVE,
    EQUIPMENT_STATUS_CALIBRATING,
    EQUIPMENT_STATUS_FAULT,
    EQUIPMENT_STATUS_OFFLINE,
    EQUIPMENT_TYPE_GATEWAY,
    EQUIPMENT_TYPE_RECORDER,
    EQUIPMENT_TYPE_SENSOR,
    RESULT_FAIL,
    RESULT_PASS,
    ROLE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    ROUTE_STATUS_COMPLETED,
    ROUTE_STATUS_IN_PROGRESS,
    ROUTE_STATUS_PLANNED,
    SOURCE_SENSOR,
    SOURCE_SIMULATE,
    STATE_ALARM,
    STATE_NORMAL,
    STATUS_USER_DISABLED,
    STATUS_USER_ENABLED,
    TRANSFER_INBOUND,
    TRANSFER_OUTBOUND,
)


class Role(str, Enum):
    """系统角色：管理员 / 仓库操作员 / 质检员。"""

    ADMIN = ROLE_ADMIN
    OPERATOR = ROLE_OPERATOR
    INSPECTOR = ROLE_INSPECTOR


class UserStatus(int, Enum):
    """账号启用状态：1 启用 / 0 禁用。"""

    ENABLED = STATUS_USER_ENABLED
    DISABLED = STATUS_USER_DISABLED


class AlarmType(str, Enum):
    """告警指标类型：温度与湿度两套独立判定。"""

    TEMP = ALARM_TYPE_TEMP
    HUMIDITY = ALARM_TYPE_HUMIDITY


class AlarmStatus(str, Enum):
    """告警记录状态：未处理 / 已确认。"""

    PENDING = ALARM_STATUS_PENDING
    CONFIRMED = ALARM_STATUS_CONFIRMED


class AlarmState(str, Enum):
    """内存状态机状态：正常 / 告警。"""

    NORMAL = STATE_NORMAL
    ALARM = STATE_ALARM


class HysteresisDecision(str, Enum):
    """滞环判定结果：维持 / 触发 / 解除（函数返回枚举，不返回布尔值）。"""

    NONE = DECISION_NONE
    TRIGGER = DECISION_TRIGGER
    RELEASE = DECISION_RELEASE


class BatchStatus(str, Enum):
    """批次生命周期状态：新建 -> 在库 -> 转运中。"""

    NEW = BATCH_STATUS_NEW
    IN_STORAGE = BATCH_STATUS_IN_STORAGE
    IN_TRANSIT = BATCH_STATUS_IN_TRANSIT


class TransferType(str, Enum):
    """流转记录操作类型：入库 / 出库。"""

    INBOUND = TRANSFER_INBOUND
    OUTBOUND = TRANSFER_OUTBOUND


class QualityResult(str, Enum):
    """质检结论：合格 / 不合格。"""

    PASS = RESULT_PASS
    FAIL = RESULT_FAIL


class EnvSource(str, Enum):
    """温湿度数据来源：仿真 / 真实传感器。"""

    SIMULATE = SOURCE_SIMULATE
    SENSOR = SOURCE_SENSOR


class RouteStatus(str, Enum):
    """运输路线状态：计划 / 运输中 / 已完成。"""

    PLANNED = ROUTE_STATUS_PLANNED
    IN_PROGRESS = ROUTE_STATUS_IN_PROGRESS
    COMPLETED = ROUTE_STATUS_COMPLETED


class EquipmentType(str, Enum):
    """设备类型：传感器 / 网关 / 记录仪。"""

    SENSOR = EQUIPMENT_TYPE_SENSOR
    GATEWAY = EQUIPMENT_TYPE_GATEWAY
    RECORDER = EQUIPMENT_TYPE_RECORDER


class EquipmentStatus(str, Enum):
    """设备运行状态：在用 / 离线 / 故障 / 校准中。"""

    ACTIVE = EQUIPMENT_STATUS_ACTIVE
    OFFLINE = EQUIPMENT_STATUS_OFFLINE
    FAULT = EQUIPMENT_STATUS_FAULT
    CALIBRATING = EQUIPMENT_STATUS_CALIBRATING
