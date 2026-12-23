"""设备维保工单服务（FR-22）：工单维护、完成联动设备、校准到期提醒推送。

业务规则集中在本层：
1. 工单关联设备须存在，下次校准时间须晚于维保时间（否则 7005）；
2. 维保完成（status=completed）时回写设备 last_calibrated_at 与校准周期，
   使设备到期日对齐下次校准时间，从而自动清除 calibration_due 中的逾期标记；
3. 校准到期提醒复用设备台账既有 list_due_for_calibration 与站内通知能力，
   按（接收人 + 标题 + 内容）去重，避免同一到期周期重复推送。

t_equipment.maintenance_record 为设备档案上的维保记录摘要，本模块工单明细
独立存于 t_maintenance_order，二者明确区分、互不覆盖。
"""

import datetime

from common.constants import (
    CALIBRATION_NOTIFY_DAYS_AHEAD,
    MAINTENANCE_STATUS_COMPLETED,
    NOTIFY_CATEGORY_SYSTEM,
    NOTIFY_PRIORITY_HIGH,
    NOTIFY_UNREAD,
)
from common.exception import (
    CalibrationTimeOrderError,
    EquipmentNotFoundError,
    MaintenanceOrderNotFoundError,
)
from dto.maintenance_order_dto import (
    MaintenanceOrderCreateDTO,
    MaintenanceOrderUpdateDTO,
    MaintenanceQueryDTO,
)
from model import (
    equipment_model,
    maintenance_order_model,
    notification_model,
    user_model,
)
from service.log_service import write_log

# 写入操作日志时使用的操作类型
_LOG_CREATE = "create_maintenance_order"
_LOG_UPDATE = "update_maintenance_order"
_LOG_NOTIFY = "push_calibration_notification"

# 校准提醒通知标题（与内容组合作为去重键）
_NOTIFY_TITLE = "设备校准到期提醒"


def _validate_time_order(maintenance_at, next_calibration_at):
    """校验下次校准时间晚于维保时间，否则抛 7005。

    入参已由 DTO 归一化为 ``YYYY-MM-DD HH:MM:SS``，字典序等价于时间序，
    可直接比较；此处用 datetime 解析以避免格式差异带来的歧义。
    """
    fmt = "%Y-%m-%d %H:%M:%S"
    try:
        start = datetime.datetime.strptime(str(maintenance_at)[:19], fmt)
        end = datetime.datetime.strptime(str(next_calibration_at)[:19], fmt)
    except (TypeError, ValueError):
        raise CalibrationTimeOrderError()
    if end <= start:
        raise CalibrationTimeOrderError()


def _sync_equipment_on_complete(values, operator):
    """维保完成后联动回写设备档案：更新上次校准时间与校准周期。

    校准周期取「维保时间 → 下次校准时间」的整数天数差（向上取整，至少 1 天），
    使 ``last_calibrated_at + calibrate_cycle_days`` 对齐下次校准时间。
    逾期标记并非独立字段，而是 calibration_due 依据到期日动态计算，
    回写后该设备自动不再出现在逾期清单，即"同步清除逾期标记"。
    """
    fmt = "%Y-%m-%d %H:%M:%S"
    start = datetime.datetime.strptime(str(values["maintenance_at"])[:19], fmt)
    end = datetime.datetime.strptime(str(values["next_calibration_at"])[:19], fmt)
    cycle_days = max(1, int((end - start).total_seconds() // 86400))
    equipment_model.update_equipment(
        values["equipment_id"],
        {
            "last_calibrated_at": values["maintenance_at"],
            "calibrate_cycle_days": cycle_days,
        },
    )
    return cycle_days


def create_order(data, operator):
    """新增维保工单：DTO 校验 + 设备存在性 + 时间先后 + 完成联动 + 日志。"""
    values = MaintenanceOrderCreateDTO.from_dict(data).values
    equipment = equipment_model.get_equipment_by_id(values["equipment_id"])
    if not equipment:
        raise EquipmentNotFoundError()
    _validate_time_order(values["maintenance_at"], values["next_calibration_at"])
    values["created_by"] = operator
    maintenance_order_model.insert_order(values)
    if values["status"] == MAINTENANCE_STATUS_COMPLETED:
        _sync_equipment_on_complete(values, operator)
    write_log(
        operator,
        _LOG_CREATE,
        "设备 %s 维保工单（%s）" % (equipment["code"], values["status"]),
        "",
    )
    return values


def update_order(order_id, fields, operator):
    """修改维保工单：校验存在性、合并时间先后、完成状态联动设备并记录日志。"""
    values = MaintenanceOrderUpdateDTO.from_dict(fields).values
    existing = maintenance_order_model.get_order_by_id(order_id)
    if not existing:
        raise MaintenanceOrderNotFoundError()
    merged = dict(existing)
    merged.update(values)
    _validate_time_order(merged["maintenance_at"], merged["next_calibration_at"])
    if values:
        maintenance_order_model.update_order(order_id, values)
    if merged["status"] == MAINTENANCE_STATUS_COMPLETED:
        _sync_equipment_on_complete(merged, operator)
    equipment = equipment_model.get_equipment_by_id(merged["equipment_id"])
    code = equipment["code"] if equipment else str(merged["equipment_id"])
    write_log(operator, _LOG_UPDATE, "设备 %s 维保工单 #%s" % (code, order_id), "")
    return {"id": order_id, "equipment_code": code, "updated": values}


def get_order(order_id):
    """工单详情；不存在返回 None，由 bp 层按需转 7003。"""
    return maintenance_order_model.get_order_by_id(order_id)


def list_orders(filters, page, page_size):
    """分页查询维保工单，按筛选条件过滤。"""
    dto = MaintenanceQueryDTO.from_dict(filters)
    return maintenance_order_model.list_orders(dto.__dict__, page, page_size)


def list_orders_total(filters):
    """工单总数，供分页控件使用。"""
    dto = MaintenanceQueryDTO.from_dict(filters)
    return maintenance_order_model.list_orders_total(dto.__dict__)


def push_calibration_due_notifications(
    operator, days_ahead=CALIBRATION_NOTIFY_DAYS_AHEAD
):
    """扫描校准到期设备并向全部启用账号推送站内通知，返回实际写入条数。

    复用设备台账既有 ``list_due_for_calibration``（不覆盖 calibration_due 逻辑）
    与 FR-17 站内通知能力（category=system、priority=high）。按接收人+标题+内容
    去重，避免同一设备同一到期周期重复提醒。alarm_id 与 batch_no 为通知表非空
    字段，校准提醒与告警无关，以 0 与空串占位，不污染告警关联口径。
    """
    due = equipment_model.list_due_for_calibration(days_ahead)
    if not due:
        return {"days_ahead": days_ahead, "equipments": 0, "pushed": 0}
    users = user_model.list_enabled_users() or []
    if not users:
        return {"days_ahead": days_ahead, "equipments": len(due), "pushed": 0}

    rows = []
    for item in due:
        due_at = item.get("due_at")
        overdue = bool(
            due_at
            and str(due_at)[:19] < datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        flag = "已逾期，请立即安排校准" if overdue else "即将到期，请提前安排校准"
        content = "设备 %s（%s）校准到期时间 %s，%s。" % (
            item["code"],
            item["name"],
            due_at,
            flag,
        )
        for user in users:
            if notification_model.exists_notice(user["id"], _NOTIFY_TITLE, content):
                continue
            rows.append(
                {
                    "user_id": user["id"],
                    "username": user["username"],
                    "alarm_id": 0,
                    "batch_no": "",
                    "title": _NOTIFY_TITLE,
                    "content": content,
                    "is_read": NOTIFY_UNREAD,
                    "category": NOTIFY_CATEGORY_SYSTEM,
                    "priority": NOTIFY_PRIORITY_HIGH,
                }
            )
    pushed = notification_model.insert_notifications(rows) if rows else 0
    if pushed:
        write_log(operator, _LOG_NOTIFY, "校准到期提醒推送 %d 条" % pushed, "")
    return {"days_ahead": days_ahead, "equipments": len(due), "pushed": pushed}
