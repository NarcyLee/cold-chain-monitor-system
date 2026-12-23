"""站内通知数据访问：所有查询与更新都以 user_id 限定归属，防止越权读取他人通知。"""

from common.tenant import get_current_enterprise_id, tenant_insert
from model.db import execute_query, execute_update

_COLUMNS = (
    "id, user_id, username, alarm_id, batch_no, title, content, is_read, created_at"
)


def insert_notifications(rows):
    """批量写入通知（每个接收人一行），返回实际写入条数。

    原有行为保持不变：row 不含 FR-16 新字段时走原 SQL（7 参数）。
    当 row 携带 category/priority 时自动分流到 insert_notifications_v2，
    以写入新增字段——旧调用方契约与既有测试均不受影响。
    """
    if rows and any("category" in row or "priority" in row for row in rows):
        return insert_notifications_v2(rows)
    count = 0
    for row in rows:
        col_sql, ph_sql, extra = tenant_insert()
        count += execute_update(
            "INSERT INTO t_notification "
            "(user_id, username, alarm_id, batch_no, title, content, is_read"
            + col_sql
            + ") VALUES (%s, %s, %s, %s, %s, %s, %s"
            + ph_sql
            + ")",
            (
                row["user_id"],
                row["username"],
                row["alarm_id"],
                row["batch_no"],
                row["title"],
                row["content"],
                row["is_read"],
            )
            + tuple(extra),
        )
    return count


def _build_where(user_id, filters):
    """构造 WHERE：user_id 强制参与，已读状态为可选筛选。"""
    clauses = ["user_id = %s"]
    params = [user_id]
    if filters and filters.get("is_read") not in (None, ""):
        clauses.append("is_read = %s")
        params.append(int(filters["is_read"]))
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("(enterprise_id = %s OR enterprise_id IS NULL)")
        params.append(enterprise_id)
    return " WHERE " + " AND ".join(clauses), params


def list_notifications(user_id, filters, page, page_size):
    """按接收人分页查询通知，未读优先、同状态按时间倒序。"""
    where, params = _build_where(user_id, filters)
    sql = (
        "SELECT "
        + _COLUMNS
        + " FROM t_notification"
        + where
        + " ORDER BY is_read ASC, created_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_notifications_total(user_id, filters):
    """按相同条件统计通知总数。"""
    where, params = _build_where(user_id, filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_notification" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def count_unread(user_id):
    """未读通知数量，用于导航铃铛红点。"""
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_notification "
        "WHERE user_id = %s AND is_read = 0",
        (user_id,),
    )
    return rows[0]["total"] if rows else 0


def mark_read(user_id, notification_id):
    """单条已读：附带 user_id 与 is_read=0 条件，受影响行数为 0 表示不存在或已读。"""
    return execute_update(
        "UPDATE t_notification SET is_read = 1 "
        "WHERE id = %s AND user_id = %s AND is_read = 0",
        (notification_id, user_id),
    )


def mark_read_batch(user_id, ids):
    """批量已读：仅更新属于当前用户且未读的记录，返回受影响行数。"""
    if not ids:
        return 0
    placeholders = ", ".join(["%s"] * len(ids))
    params = [user_id] + list(ids)
    return execute_update(
        "UPDATE t_notification SET is_read = 1 "
        "WHERE user_id = %s AND is_read = 0 AND id IN (" + placeholders + ")",
        tuple(params),
    )


# ===================================================================
# 以下为 FR-16 授权新增的只读增强方法：原字段、原方法定义保持不变
# ===================================================================

# 增强列表查询列：在原 9 字段基础上追加 category/priority/read_at
_COLUMNS_V2 = (
    "id, user_id, username, alarm_id, batch_no, title, content, is_read, "
    "created_at, category, priority, read_at"
)


def _build_where_v2(user_id, filters):
    """构造增强 WHERE：user_id 强制参与，is_read/category/priority 可选筛选。"""
    clauses = ["user_id = %s"]
    params = [user_id]
    if filters and filters.get("is_read") not in (None, ""):
        clauses.append("is_read = %s")
        params.append(int(filters["is_read"]))
    if filters and filters.get("category"):
        clauses.append("category = %s")
        params.append(filters["category"])
    if filters and filters.get("priority"):
        clauses.append("priority = %s")
        params.append(filters["priority"])
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("(enterprise_id = %s OR enterprise_id IS NULL)")
        params.append(enterprise_id)
    return " WHERE " + " AND ".join(clauses), params


def list_notifications_v2(user_id, filters, page, page_size):
    """增强分页查询：返回含 category/priority/read_at 的本人通知。"""
    where, params = _build_where_v2(user_id, filters)
    sql = (
        "SELECT "
        + _COLUMNS_V2
        + " FROM t_notification"
        + where
        + " ORDER BY is_read ASC, created_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_notifications_v2_total(user_id, filters):
    """增强列表总数，供分页控件使用。"""
    where, params = _build_where_v2(user_id, filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_notification" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def mark_all_read(user_id):
    """一键已读：更新本人全部未读记录，同时写入 read_at=NOW()，返回受影响行数。"""
    return execute_update(
        "UPDATE t_notification SET is_read = 1, read_at = NOW() "
        "WHERE user_id = %s AND is_read = 0",
        (user_id,),
    )


def count_by_category(user_id):
    """按分类统计本人通知，返回 [{category, total}]。"""
    return execute_query(
        "SELECT category, COUNT(*) AS total FROM t_notification "
        "WHERE user_id = %s GROUP BY category ORDER BY total DESC",
        (user_id,),
    )


def count_by_priority(user_id):
    """按优先级统计本人通知，返回 [{priority, total}]。"""
    return execute_query(
        "SELECT priority, COUNT(*) AS total FROM t_notification "
        "WHERE user_id = %s GROUP BY priority ORDER BY total DESC",
        (user_id,),
    )


def exists_notice(user_id, title, content):
    """判断某用户是否已存在相同标题与内容的通知，用于校准提醒去重（FR-22）。"""
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_notification "
        "WHERE user_id = %s AND title = %s AND content = %s",
        (user_id, title, content),
    )
    return bool(rows and rows[0]["total"] > 0)


def insert_notifications_v2(rows):
    """批量写入通知（含 FR-16 新增 category/priority 字段），返回写入条数。

    由 insert_notifications 在 row 携带新字段时自动分流调用；
    category/priority 缺省时仍用默认值兜底，保证调用方兼容。
    """
    count = 0
    for row in rows:
        col_sql, ph_sql, extra = tenant_insert()
        count += execute_update(
            "INSERT INTO t_notification "
            "(user_id, username, alarm_id, batch_no, title, content, is_read, "
            "category, priority" + col_sql + ") "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s" + ph_sql + ")",
            (
                row["user_id"],
                row["username"],
                row["alarm_id"],
                row["batch_no"],
                row["title"],
                row["content"],
                row["is_read"],
                row.get("category", "alarm"),
                row.get("priority", "normal"),
            )
            + tuple(extra),
        )
    return count
