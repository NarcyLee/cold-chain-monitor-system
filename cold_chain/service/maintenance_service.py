"""设备维保工单服务（FR-22）：维保申请提交、管理员审核（办结/驳回）、校准提醒推送。

业务规则集中在本层：
1. 维保工单为「维保申请 + 维保结果合一」：操作员提交申请仅填写设备与异常描述
   （申请人取当前登录账号、审核状态固定 pending 待审核，不填维保结果/内容/时间）；
2. 管理员审核：办结（completed）须填写维保时间、维保人、维保内容、维保结果、
   下次校准时间，校验下次校准时间晚于维保时间（否则 7005）；驳回（rejected）须填审核意见；
   仅待审核（pending）工单可审核（否则 7004），工单不存在抛 7003；
3. 办结时回写设备 last_calibrated_at 与校准周期，使设备到期日对齐下次校准时间，
   从而自动清除 calibration_due 中的逾期标记；
4. 校准到期提醒复用设备台账既有 list_due_for_calibration 与站内通知能力，
   按（接收人 + 标题 + 内容）去重，避免同一到期周期重复推送。

t_equipment.maintenance_record 为设备档案上的维保记录摘要，本模块工单明细
独立存于 t_maintenance_order，二者明确区分、互不覆盖。
"""

import datetime

from common.constants import (
    CALIBRATION_NOTIFY_DAYS_AHEAD,
    MAINTENANCE_STATUS_COMPLETED,
    MAINTENANCE_STATUS_PENDING,
    NOTIFY_CATEGORY_SYSTEM,
    NOTIFY_PRIORITY_HIGH,
    NOTIFY_UNREAD,
)
from common.exception import (
    CalibrationTimeOrderError,
    EquipmentNotFoundError,
    MaintenanceOrderNotFoundError,
    MaintenanceStatusError,
)
from dto.maintenance_order_dto import (
    MaintenanceOrderCreateDTO,
    MaintenanceOrderReviewDTO,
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
_LOG_REVIEW = "review_maintenance_order"
_LOG_NOTIFY = "push_calibration_notification"

# 校准提醒通知标题（与内容组合作为去重键）
_NOTIFY_TITLE = "设备校准到期提醒"

_TIME_FMT = "%Y-%m-%d %H:%M:%S"


def _now_text():
    """当前时间统一格式文本，用于记录审核时间。"""
    return datetime.datetime.now().strftime(_TIME_FMT)


def _validate_time_order(maintenance_at, next_calibration_at):
    """校验下次校准时间晚于维保时间，否则抛 7005。

    入参已由 DTO 归一化为 ``YYYY-MM-DD HH:MM:SS``，字典序等价于时间序，
    可直接比较；此处用 datetime 解析以避免格式差异带来的歧义。
    """
    fmt = _TIME_FMT
    try:
        start = datetime.datetime.strptime(str(maintenance_at)[:19], fmt)
        end = datetime.datetime.strptime(str(next_calibration_at)[:19], fmt)
    except (TypeError, ValueError):
        raise CalibrationTimeOrderError()
    if end <= start:
        raise CalibrationTimeOrderError()


def _sync_equipment_on_complete(values, operator):
    """维保办结后联动回写设备档案：更新上次校准时间与校准周期。

    校准周期取「维保时间 → 下次校准时间」的整数天数差（向下取整，至少 1 天），
    使 ``last_calibrated_at + calibrate_cycle_days`` 对齐下次校准时间。
    逾期标记并非独立字段，而是 calibration_due 依据到期日动态计算，
    回写后该设备自动不再出现在逾期清单，即"同步清除逾期标记"。
    """
    fmt = _TIME_FMT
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


def create_order(data, applicant):
    """提交维保申请：DTO 校验 + 设备存在性校验 + 落库（待审核）+ 日志。

    仅接受关联设备与异常描述，申请人生成规则由本层注入，审核状态固定 pending；
    操作员无法填写维保结果、维保内容或修改完成状态。
    """
    values = MaintenanceOrderCreateDTO.from_dict(data).values
    equipment = equipment_model.get_equipment_by_id(values["equipment_id"])
    if not equipment:
        raise EquipmentNotFoundError()
    values["applicant"] = applicant
    values["review_status"] = MAINTENANCE_STATUS_PENDING
    maintenance_order_model.insert_order(values)
    write_log(
        applicant,
        _LOG_CREATE,
        "设备 %s 维保申请" % equipment["code"],
        "",
    )
    return values


def review_order(order_id, data, reviewer):
    """管理员审核维保工单（办结/驳回）：校验状态与时间先后、回写设备并写日志。

    仅待审核（pending）工单可审核；办结时回写设备校准信息；驳回时仅记录审核
    意见与审核人，不联动设备。
    """
    values = MaintenanceOrderReviewDTO.from_dict(data).values
    existing = maintenance_order_model.get_order_by_id(order_id)
    if not existing:
        raise MaintenanceOrderNotFoundError()
    if existing.get("review_status") != MAINTENANCE_STATUS_PENDING:
        raise MaintenanceStatusError("仅待审核的维保工单可审核")
    update_fields = {
        "review_status": values["review_status"],
        "reviewer": reviewer,
        "review_comment": values.get("review_comment"),
        "reviewed_at": _now_text(),
    }
    if values["review_status"] == MAINTENANCE_STATUS_COMPLETED:
        _validate_time_order(values["maintenance_at"], values["next_calibration_at"])
        update_fields.update(
            {
                "maintenance_at": values["maintenance_at"],
                "maintainer": values["maintainer"],
                "content": values["content"],
                "result": values["result"],
                "next_calibration_at": values["next_calibration_at"],
            }
        )
    maintenance_order_model.update_order(order_id, update_fields)
    equipment = equipment_model.get_equipment_by_id(existing["equipment_id"])
    code = equipment["code"] if equipment else str(existing["equipment_id"])
    if values["review_status"] == MAINTENANCE_STATUS_COMPLETED:
        merged = dict(existing)
        merged.update(update_fields)
        _sync_equipment_on_complete(merged, reviewer)
        detail = "设备 %s 维保工单 #%s 办结" % (code, order_id)
    else:
        detail = "设备 %s 维保工单 #%s 驳回" % (code, order_id)
    write_log(reviewer, _LOG_REVIEW, detail, "")
    return {
        "id": order_id,
        "equipment_code": code,
        "review_status": values["review_status"],
        "updated": update_fields,
    }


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
            due_at and str(due_at)[:19] < datetime.datetime.now().strftime(_TIME_FMT)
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
