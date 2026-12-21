"""数据字典数据访问：只读检索 + 管理员维护，全部参数化查询。

数据字典仅用于术语展示与检索，不改变任何业务枚举的判定逻辑；
按 (dict_type, code) 唯一，重复新增返回 0 行由 service 抛 8001。
"""

from model.db import execute_query, execute_update

_COLUMNS = (
    "id, dict_type, code, label, description, sort_order, enabled, remark, "
    "created_by, created_at"
)


def _build_where(filters):
    """构造参数化 WHERE：类型/编码/启用状态/关键字均可选。"""
    clauses = []
    params = []
    if filters and filters.get("dict_type"):
        clauses.append("dict_type = %s")
        params.append(filters["dict_type"])
    if filters and filters.get("code"):
        clauses.append("code = %s")
        params.append(filters["code"])
    if filters and filters.get("enabled") not in (None, ""):
        clauses.append("enabled = %s")
        params.append(int(filters["enabled"]))
    if filters and filters.get("keyword"):
        clauses.append("(label LIKE %s OR code LIKE %s)")
        kw = "%" + str(filters["keyword"]) + "%"
        params.extend([kw, kw])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def list_dicts(filters, page, page_size):
    """分页查询字典条目，按类型与展示顺序排列。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _COLUMNS
        + " FROM t_data_dict"
        + where
        + " ORDER BY dict_type ASC, sort_order ASC, id ASC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_dicts_total(filters):
    """按相同条件统计字典条目总数。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_data_dict" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def get_by_type_code(dict_type, code):
    """按类型+编码查询单条，供唯一性校验。"""
    rows = execute_query(
        "SELECT " + _COLUMNS + " FROM t_data_dict "
        "WHERE dict_type = %s AND code = %s",
        (dict_type, code),
    )
    return rows[0] if rows else None


def insert_dict(data):
    """新增字典条目，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_data_dict "
        "(dict_type, code, label, description, sort_order, enabled, remark, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            data["dict_type"],
            data["code"],
            data["label"],
            data.get("description"),
            data.get("sort_order", 0),
            data.get("enabled", 1),
            data.get("remark"),
            data.get("created_by"),
        ),
    )


def update_dict(dict_id, fields):
    """修改字典条目：仅更新白名单字段，返回受影响行数。"""
    allowed = ("label", "description", "sort_order", "enabled", "remark")
    sets = []
    params = []
    for key in allowed:
        if key in fields:
            sets.append(key + " = %s")
            params.append(fields[key])
    if not sets:
        return 0
    params.append(dict_id)
    return execute_update(
        "UPDATE t_data_dict SET " + ", ".join(sets) + " WHERE id = %s", tuple(params)
    )


def delete_dict(dict_id):
    """删除字典条目（字典允许删除，与通知不同），返回受影响行数。"""
    return execute_update("DELETE FROM t_data_dict WHERE id = %s", (dict_id,))
