"""网关访问日志数据访问层：写库与查询，全部参数化，禁止拼接 SQL。

仅操作新建的 t_gateway_access_log 表，不触碰任何既有业务表。
"""

from model.db import execute_query, execute_update


def insert_access_log(row):
    """写入一条网关访问日志，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_gateway_access_log "
        "(request_id, method, path, ip, status_code, cost_ms) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (
            row.get("request_id", ""),
            row.get("method", ""),
            row.get("path", ""),
            row.get("ip", ""),
            row.get("status_code", 0),
            row.get("cost_ms", 0),
        ),
    )


def _build_where(ip=None, status_code=None):
    """构造参数化 WHERE 子句，返回 (sql片段, params)。"""
    clauses = []
    params = []
    if ip:
        clauses.append("ip = %s")
        params.append(ip)
    if status_code is not None:
        clauses.append("status_code = %s")
        params.append(status_code)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, tuple(params)


def count_access_logs(ip=None, status_code=None):
    """按条件统计访问日志条数。"""
    where, params = _build_where(ip, status_code)
    rows = execute_query(
        "SELECT COUNT(*) AS cnt FROM t_gateway_access_log" + where, params
    )
    return rows[0]["cnt"] if rows else 0


def list_access_logs(page, page_size, ip=None, status_code=None):
    """分页查询访问日志，按创建时间倒序、id 倒序，OFFSET 服务端计算。"""
    where, params = _build_where(ip, status_code)
    offset = (page - 1) * page_size
    sql = (
        "SELECT id, request_id, method, path, ip, status_code, cost_ms, created_at "
        "FROM t_gateway_access_log"
        + where
        + " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
    )
    return execute_query(sql, params + (page_size, offset))
