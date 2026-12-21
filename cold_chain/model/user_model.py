"""用户账号数据访问：只封装 t_user 的读写，不实现业务规则。"""

from model.db import execute_query, execute_update

# 查询列表时不返回 password_hash，避免敏感哈希外泄
_LIST_COLUMNS = "id, username, role, status, created_at"

# 允许更新的字段白名单，防止外部传入非法字段名拼入 SET 子句
_UPDATABLE = ("status", "role", "password_hash")


def get_user_by_username(username):
    """按账号查询，不存在返回 None。"""
    rows = execute_query(
        "SELECT id, username, password_hash, role, status, created_at "
        "FROM t_user WHERE username = %s",
        (username,),
    )
    return rows[0] if rows else None


def get_user_by_id(user_id):
    """按主键查询。"""
    rows = execute_query(
        "SELECT id, username, password_hash, role, status, created_at "
        "FROM t_user WHERE id = %s",
        (user_id,),
    )
    return rows[0] if rows else None


def list_users(filters, page, page_size):
    """分页查询账号列表，支持账号模糊、角色、状态筛选；不返回密码哈希。"""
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
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = execute_query("SELECT COUNT(*) AS total FROM t_user" + where, tuple(params))
    return rows[0]["total"] if rows else 0


def insert_user(data):
    """新增账号，密码哈希由 service 层生成后传入。"""
    return execute_update(
        "INSERT INTO t_user (username, password_hash, role, status) VALUES (%s, %s, %s, %s)",
        (data["username"], data["password_hash"], data["role"], data.get("status", 1)),
    )


def list_enabled_users():
    """查询全部启用账号，供告警通知按接收人分发。"""
    return execute_query(
        "SELECT id, username, role FROM t_user WHERE status = %s ORDER BY id",
        (1,),
    )


def update_user(user_id, fields):
    """修改账号字段：仅白名单字段拼入参数化 SET 子句，禁止改自身角色由 service 判定。"""
    items = {key: value for key, value in fields.items() if key in _UPDATABLE}
    if not items:
        return 0
    assignments = ", ".join(key + " = %s" for key in items)
    params = list(items.values()) + [user_id]
    return execute_update(
        "UPDATE t_user SET " + assignments + " WHERE id = %s", tuple(params)
    )
