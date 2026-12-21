"""站内通知服务：告警推送、本人通知查询与已读标记。

权限约定：所有查询与已读操作均由路由层从 token 取出 user_id 后传入，服务层
不接受外部指定的接收人，确保只能操作本人通知。
"""

from common.constants import (
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    NOTIFY_CATEGORY_ALARM,
    NOTIFY_PRIORITY_HIGH,
    NOTIFY_UNREAD,
)
from common.exception import NotificationNotFoundError
from dto.notification_dto import NotificationBatchReadDTO, NotificationQueryDTO
from dto.notification_enhanced_dto import NotificationEnhancedQueryDTO
from model import alert_model, notification_model, user_model

# 告警指标中文名与单位，用于通知标题与正文
_ALARM_TYPE_META = {
    ALARM_TYPE_TEMP: ("温度", "℃"),
    ALARM_TYPE_HUMIDITY: ("湿度", "%RH"),
}


def push_alarm_notification(alarm_record):
    """告警生成后向全部启用账号推送站内通知，返回生成条数。

    ``alarm_record`` 为滞环判定写入的告警快照，不含主键，因此按批次与类型
    回查最新一条告警取得 alarm_id；无接收人或查不到告警时返回 0。
    """
    alarm = alert_model.get_latest_alarm(
        alarm_record["batch_no"], alarm_record["alarm_type"]
    )
    if not alarm:
        return 0

    users = user_model.list_enabled_users() or []
    if not users:
        return 0

    label, unit = _ALARM_TYPE_META.get(alarm_record["alarm_type"], ("指标", ""))
    title = "冷链告警：%s超限" % label
    content = "批次 %s 的%s采集值 %s%s 超过上限 %s%s，请及时处理。" % (
        alarm_record["batch_no"],
        label,
        "%.2f" % float(alarm_record["trigger_value"]),
        unit,
        "%.2f" % float(alarm_record["threshold"]),
        unit,
    )
    rows = [
        {
            "user_id": user["id"],
            "username": user["username"],
            "alarm_id": alarm["id"],
            "batch_no": alarm_record["batch_no"],
            "title": title,
            "content": content,
            "is_read": NOTIFY_UNREAD,
            # FR-16：告警推送归类为 alarm，优先级 high
            "category": NOTIFY_CATEGORY_ALARM,
            "priority": NOTIFY_PRIORITY_HIGH,
        }
        for user in users
    ]
    return notification_model.insert_notifications(rows)


def list_notifications(filters, page, page_size, user_id):
    """分页查询本人通知，已读状态取值先行校验。"""
    dto = NotificationQueryDTO.from_dict(filters)
    return notification_model.list_notifications(
        user_id, {"is_read": dto.is_read}, page, page_size
    )


def list_notifications_total(filters, user_id):
    """本人通知总数，供分页控件使用。"""
    dto = NotificationQueryDTO.from_dict(filters)
    return notification_model.list_notifications_total(
        user_id, {"is_read": dto.is_read}
    )


def unread_count(user_id):
    """本人未读通知数量。"""
    return notification_model.count_unread(user_id)


def mark_read(notification_id, user_id):
    """单条标记已读；不属于本人或不存在统一抛 6001。"""
    affected = notification_model.mark_read(user_id, notification_id)
    if affected == 0:
        raise NotificationNotFoundError()
    return {"id": notification_id, "is_read": 1}


def mark_read_batch(data, user_id):
    """批量标记已读，仅影响本人未读记录，返回实际更新条数。"""
    dto = NotificationBatchReadDTO.from_dict(data)
    updated = notification_model.mark_read_batch(user_id, dto.ids)
    return {"updated": updated}


# ===================================================================
# 以下为 FR-16 授权新增的增强服务方法：原方法定义保持不变
# ===================================================================


def list_notifications_v2(filters, page, page_size, user_id):
    """增强分页查询：校验分类/优先级白名单后返回含新字段的本人通知。"""
    dto = NotificationEnhancedQueryDTO.from_dict(filters)
    return notification_model.list_notifications_v2(
        user_id,
        {
            "is_read": dto.is_read,
            "category": dto.category,
            "priority": dto.priority,
        },
        page,
        page_size,
    )


def list_notifications_v2_total(filters, user_id):
    """增强列表总数，供分页控件使用。"""
    dto = NotificationEnhancedQueryDTO.from_dict(filters)
    return notification_model.list_notifications_v2_total(
        user_id,
        {
            "is_read": dto.is_read,
            "category": dto.category,
            "priority": dto.priority,
        },
    )


def stats(user_id):
    """本人通知统计：未读数、按分类/优先级分布（缺失项补零）。

    统计范围仅限本人，不泄露他人通知；分类与优先级分布按固定顺序输出全量枚举，
    缺失项补 0，便于前端稳定渲染。
    """
    from common.constants import NOTIFY_CATEGORIES, NOTIFY_PRIORITIES

    unread = notification_model.count_unread(user_id)
    category_map = {
        row["category"]: row["total"]
        for row in notification_model.count_by_category(user_id)
    }
    priority_map = {
        row["priority"]: row["total"]
        for row in notification_model.count_by_priority(user_id)
    }
    return {
        "unread": unread,
        "by_category": [
            {"category": code, "count": category_map.get(code, 0)}
            for code in NOTIFY_CATEGORIES
        ],
        "by_priority": [
            {"priority": code, "count": priority_map.get(code, 0)}
            for code in NOTIFY_PRIORITIES
        ],
    }


def mark_all_read(user_id):
    """一键将本人全部未读标为已读，返回实际更新条数。"""
    return {"updated": notification_model.mark_all_read(user_id)}
