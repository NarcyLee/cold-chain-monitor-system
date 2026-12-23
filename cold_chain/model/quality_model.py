"""质检单数据访问：允许多次提交，溯源取最新一条。"""

from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update

_LIST_COLUMNS = "id, batch_no, result, remark, inspector, created_at"


def _build_where(filters):
    """按批次编号与结论构造参数化 WHERE。"""
    clauses = []
    params = []
    if not filters:
        enterprise_id = get_current_enterprise_id()
        if enterprise_id is None:
            return "", params
        return " WHERE enterprise_id = %s", [enterprise_id]
    if filters.get("batch_no"):
        clauses.append("batch_no = %s")
        params.append(filters["batch_no"])
    if filters.get("result"):
        clauses.append("result = %s")
        params.append(filters["result"])
    # 提交时间段为报表导出的可选条件，质检列表接口不传时不改变原行为
    if filters.get("start_time"):
        clauses.append("created_at >= %s")
        params.append(filters["start_time"])
    if filters.get("end_time"):
        clauses.append("created_at <= %s")
        params.append(filters["end_time"])
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def insert_quality_check(data):
    """存档质检结果。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_quality_check (batch_no, result, remark, inspector"
        + col_sql
        + ") VALUES (%s, %s, %s, %s"
        + ph_sql
        + ")",
        (data["batch_no"], data["result"], data.get("remark"), data["inspector"])
        + tuple(extra),
    )


def list_quality_checks(filters, page, page_size):
    """分页查询质检单，按提交时间倒序。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_quality_check"
        + where
        + " ORDER BY created_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_quality_checks_total(filters):
    """按相同条件统计质检单总数。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_quality_check" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def get_latest_quality_check(batch_no):
    """按 created_at 倒序取最新一条作为当前结论。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_quality_check WHERE batch_no = %s"
        + clause
        + " ORDER BY created_at DESC LIMIT 1",
        tuple([batch_no] + extra),
    )
    return rows[0] if rows else None
