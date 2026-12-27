"""用户账号数据访问：只封装 t_user 的读写，不实现业务规则。

FR-23 多租户扩展：t_user 新增 enterprise_id / nickname / avatar；
列表与更新查询在当前租户上下文非空时自动追加 enterprise_id 过滤，
未设置租户上下文（历史老账号 / 原单测）时 SQL 与改造前保持一致。
"""

from common.tenant import get_current_enterprise_id, tenant_clause
from model.db import execute_query, execute_update

# 查询列表时不返回 password_hash，避免敏感哈希外泄
_LIST_COLUMNS = (
    "id, username, role, status, created_at, enterprise_id, nickname, avatar, "
    "phone, must_change"
)

# 允许更新的字段白名单，防止外部传入非法字段名拼入 SET 子句
_UPDATABLE = (
    "status",
    "role",
    "password_hash",
    "nickname",
    "avatar",
    "phone",
    "must_change",
    "username",
)

_USER_COLUMNS = (
    "id, username, password_hash, role, status, created_at, "
    "enterprise_id, nickname, avatar, phone, must_change"
)


def get_user_by_username(username):
    """按账号查询，不存在返回 None（登录入口不按租户过滤，账号全局唯一）。"""
    rows = execute_query(
        "SELECT " + _USER_COLUMNS + " FROM t_user WHERE username = %s",
        (username,),
    )
    return rows[0] if rows else None


def get_user_by_phone(phone):
    """按绑定手机号查询（登录/找回密码入口不按租户过滤，手机号全局唯一）。"""
    rows = execute_query(
        "SELECT " + _USER_COLUMNS + " FROM t_user WHERE phone = %s",
        (phone,),
    )
    return rows[0] if rows else None


def get_user_by_id(user_id):
    """按主键查询；当前租户上下文非空时只允许查询本企业成员。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT " + _USER_COLUMNS + " FROM t_user WHERE id = %s" + clause,
        tuple([user_id] + extra),
    )
    return rows[0] if rows else None


def list_users(filters, page, page_size):
    """分页查询账号列表，支持账号模糊、角色、状态筛选；不返回密码哈希。

    当前租户上下文非空时仅返回本企业成员（企业超级管理员成员管理）。
    """
    clauses = []
    params = []
    if filters and filters.get("username"):
        clauses.append("username LIKE %s")
        params.append("%" + str(filters["username"]) + "%")
    if filters and filters.get("role"):
        clauses.append("role = %s")
        params.append(filters["role"])
    if filters and filters.get("status") not in (None, ""):
        clauses.append("status = %s")
        params.append(int(filters["status"]))
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_user"
        + where
        + " ORDER BY id LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_users_total(filters):
    """按相同筛选条件统计总数，供分页控件使用。"""
    clauses = []
    params = []
    if filters and filters.get("username"):
        clauses.append("username LIKE %s")
        params.append("%" + str(filters["username"]) + "%")
    if filters and filters.get("role"):
        clauses.append("role = %s")
        params.append(filters["role"])
    if filters and filters.get("status") not in (None, ""):
        clauses.append("status = %s")
        params.append(int(filters["status"]))
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = execute_query("SELECT COUNT(*) AS total FROM t_user" + where, tuple(params))
    return rows[0]["total"] if rows else 0


def insert_user(data):
    """新增账号，密码哈希由 service 层生成后传入。

    仅当显式传入 enterprise_id/nickname/avatar 或当前租户上下文非空时追加新列，
    保持原有 4 参数调用 SQL 与参数完全不变（基线测试兼容）。
    """
    enterprise_id = data.get("enterprise_id")
    if enterprise_id is None and get_current_enterprise_id() is not None:
        enterprise_id = get_current_enterprise_id()

    extra_columns = ""
    extra_placeholders = ""
    extra_params = []
    if enterprise_id is not None:
        extra_columns += ", enterprise_id"
        extra_placeholders += ", %s"
        extra_params.append(enterprise_id)
    for column in ("nickname", "avatar", "phone", "must_change"):
        if column in data:
            extra_columns += ", " + column
            extra_placeholders += ", %s"
            extra_params.append(data.get(column))

    return execute_update(
        "INSERT INTO t_user (username, password_hash, role, status"
        + extra_columns
        + ") VALUES (%s, %s, %s, %s"
        + extra_placeholders
        + ")",
        (
            data["username"],
            data["password_hash"],
            data["role"],
            data.get("status", 1),
        )
        + tuple(extra_params),
    )


def list_enabled_users():
    """查询全部启用账号，供告警通知按接收人分发。

    存在租户上下文时仅查询本企业启用账号，避免通知扩散到其他企业。
    """
    clause, extra = tenant_clause()
    return execute_query(
        "SELECT id, username, role FROM t_user WHERE status = %s"
        + clause
        + " ORDER BY id",
        tuple([1] + extra),
    )


def update_user(user_id, fields):
    """修改账号字段：仅白名单字段拼入参数化 SET 子句，禁止改自身角色由 service 判定。

    存在租户上下文时追加 enterprise_id 条件，防止跨企业修改成员。
    """
    items = {key: value for key, value in fields.items() if key in _UPDATABLE}
    if not items:
        return 0
    assignments = ", ".join(key + " = %s" for key in items)
    params = list(items.values()) + [user_id]
    clause, extra = tenant_clause()
    params.extend(extra)
    return execute_update(
        "UPDATE t_user SET " + assignments + " WHERE id = %s" + clause,
        tuple(params),
    )
