"""操作日志数据访问：只追加不删除，支持参数化筛选与时间倒序分页。"""

from common.tenant import get_current_enterprise_id, tenant_insert
from model.db import execute_query, execute_update


def _build_where(filters):
    """按筛选条件构造参数化 WHERE 子句，返回 (where_sql, params)。"""
    clauses = []
    params = []
    if not filters:
        enterprise_id = get_current_enterprise_id()
        if enterprise_id is None:
            return "", params
        return " WHERE enterprise_id = %s", [enterprise_id]
    if filters.get("operator"):
        clauses.append("operator LIKE %s")
        params.append("%" + str(filters["operator"]) + "%")
    if filters.get("operation_type"):
        clauses.append("operation_type = %s")
        params.append(filters["operation_type"])
    if filters.get("keyword"):
        clauses.append("content LIKE %s")
        params.append("%" + str(filters["keyword"]) + "%")
    if filters.get("start_time"):
        clauses.append("created_at >= %s")
        params.append(filters["start_time"])
    if filters.get("end_time"):
        clauses.append("created_at <= %s")
        params.append(filters["end_time"])
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("(enterprise_id = %s OR enterprise_id IS NULL)")
        params.append(enterprise_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def insert_log(operator, operation_type, content, ip):
    """写入操作日志，记录操作人、时间、类型、内容、IP。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_operation_log (operator, operation_type, content, ip"
        + col_sql
        + ") VALUES (%s, %s, %s, %s"
        + ph_sql
        + ")",
        (operator, operation_type, content, ip) + tuple(extra),
    )


def query_logs(filters, page, page_size):
    """按操作人、类型、关键字、时间范围检索，按时间倒序分页。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT id, operator, operation_type, content, ip, created_at "
        "FROM t_operation_log" + where + " ORDER BY created_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def query_logs_total(filters):
    """按相同条件统计日志总数，供分页控件使用。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_operation_log" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0
