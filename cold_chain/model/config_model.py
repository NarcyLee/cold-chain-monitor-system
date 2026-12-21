"""系统参数配置数据访问：只读检索 + 管理员维护，全部参数化查询。

仅提供配置值的展示与维护，不接入现有业务判定逻辑（阈值/滞环/质检规则
仍按原实现），避免改动任何业务规则；按 config_key 唯一，重复新增返回冲突。
"""

from model.db import execute_query, execute_update

_COLUMNS = (
    "id, config_key, config_value, config_group, description, value_type, "
    "enabled, remark, updated_by, created_at, updated_at"
)


def _build_where(filters):
    """构造参数化 WHERE：分组/启用状态/关键字均可选。"""
    clauses = []
    params = []
    if filters and filters.get("config_group"):
        clauses.append("config_group = %s")
        params.append(filters["config_group"])
    if filters and filters.get("enabled") not in (None, ""):
        clauses.append("enabled = %s")
        params.append(int(filters["enabled"]))
    if filters and filters.get("keyword"):
        clauses.append("(config_key LIKE %s OR description LIKE %s)")
        kw = "%" + str(filters["keyword"]) + "%"
        params.extend([kw, kw])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def list_configs(filters, page, page_size):
    """分页查询系统参数，按分组与键名排列。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _COLUMNS
        + " FROM t_system_config"
        + where
        + " ORDER BY config_group ASC, config_key ASC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_configs_total(filters):
    """按相同条件统计系统参数总数。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_system_config" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def get_by_key(config_key):
    """按参数键查询单条，供唯一性校验。"""
    rows = execute_query(
        "SELECT " + _COLUMNS + " FROM t_system_config WHERE config_key = %s",
        (config_key,),
    )
    return rows[0] if rows else None


def insert_config(data):
    """新增系统参数，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_system_config "
        "(config_key, config_value, config_group, description, value_type, enabled, remark, updated_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            data["config_key"],
            data["config_value"],
            data["config_group"],
            data.get("description"),
            data.get("value_type", "string"),
            data.get("enabled", 1),
            data.get("remark"),
            data.get("updated_by"),
        ),
    )


def update_config(config_id, fields):
    """修改系统参数：仅更新白名单字段，返回受影响行数。"""
    allowed = (
        "config_value",
        "description",
        "value_type",
        "enabled",
        "remark",
        "updated_by",
    )
    sets = []
    params = []
    for key in allowed:
        if key in fields:
            sets.append(key + " = %s")
            params.append(fields[key])
    if not sets:
        return 0
    params.append(config_id)
    return execute_update(
        "UPDATE t_system_config SET " + ", ".join(sets) + " WHERE id = %s",
        tuple(params),
    )
