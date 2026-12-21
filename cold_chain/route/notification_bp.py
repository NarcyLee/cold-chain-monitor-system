"""站内通知路由：三种角色均可访问，但只能操作本人的通知。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, notification_service

notification_bp = Blueprint("notification", __name__, url_prefix="/api")


def _current_user():
    """从 token 取当前用户 (user_id, username)，不接受请求参数指定接收人。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )
    return payload["user_id"], payload["username"]


@notification_bp.get("/notifications/unread-count")
def unread_count():
    """本人未读通知数量，供导航铃铛红点使用。"""
    user_id, _ = _current_user()
    return success({"unread": notification_service.unread_count(user_id)})


@notification_bp.get("/notifications")
def list_notifications():
    """分页查询本人通知，可按已读状态筛选。"""
    user_id, _ = _current_user()
    page, page_size = parse_paging(request.args)
    items = notification_service.list_notifications(
        request.args, page, page_size, user_id
    )
    total = notification_service.list_notifications_total(request.args, user_id)
    return page_result(items, total, page, page_size)


@notification_bp.put("/notifications/read")
def mark_read_batch():
    """批量标记本人通知为已读，最多 100 条。"""
    user_id, _ = _current_user()
    data = request.get_json() or {}
    return success(notification_service.mark_read_batch(data, user_id))


@notification_bp.put("/notifications/<int:notification_id>/read")
def mark_read(notification_id):
    """单条标记已读，非本人或不存在的通知统一返回 6001。"""
    user_id, _ = _current_user()
    return success(notification_service.mark_read(notification_id, user_id))


# ===================================================================
# 以下为 FR-16 授权新增接口（57～59）：原 4 条路由保持不变
# ===================================================================


@notification_bp.get("/notifications/v2")
def list_notifications_v2():
    """增强列表：按 is_read/category/priority 筛选，返回含新字段的本人通知。"""
    user_id, _ = _current_user()
    page, page_size = parse_paging(request.args)
    items = notification_service.list_notifications_v2(
        request.args, page, page_size, user_id
    )
    total = notification_service.list_notifications_v2_total(request.args, user_id)
    return page_result(items, total, page, page_size)


@notification_bp.get("/notifications/stats")
def stats():
    """本人通知统计：未读数、按分类/优先级分布（缺失补零）。"""
    user_id, _ = _current_user()
    return success(notification_service.stats(user_id))


@notification_bp.put("/notifications/read-all")
def mark_all_read():
    """一键将本人全部未读标为已读（含 read_at），返回实际更新条数。"""
    user_id, _ = _current_user()
    return success(notification_service.mark_all_read(user_id))
