"""操作日志审计数据访问层：基于 t_operation_log 的只读聚合查询。

设计要点：
1. 不新建数据表——审计分析全部来自 t_operation_log 既有记录的聚合，复用
   idx_created_at / idx_operator_created / idx_type_created 索引；
2. 全部参数化查询，时间值只进入 params，不拼接进 SQL 字符串；IN 列表按
   参数个数生成占位符，不把业务取值拼进 SQL；
3. 只提供只读聚合方法，不写入、不删除、不改动 t_operation_log 表结构；
4. 异常行为查询按操作人分组并返回最近发生时间，供 service 层判定等级。
"""

from common.tenant import get_current_enterprise_id
from model.db import execute_query


def _append_tenant(params):
    """按当前租户上下文追加日志归属过滤条件，返回 SQL 片段；无上下文返回空。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        return ""
    params.append(enterprise_id)
    return " AND enterprise_id = %s"


def _time_clause(column, start_time, end_time, params):
    """按时间列构造可选范围条件，返回 SQL 片段；参数通过 params 收集。"""
    clauses = []
    if start_time:
        clauses.append(" AND %s >= %%s" % column)
        params.append(start_time)
    if end_time:
        clauses.append(" AND %s <= %%s" % column)
        params.append(end_time)
    return "".join(clauses)


def count_logs(start_time=None, end_time=None):
    """统计时间范围内的日志总数。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = "SELECT COUNT(*) AS total FROM t_operation_log WHERE 1=1" + where
    rows = execute_query(sql, tuple(params))
    return rows[0]["total"] if rows else 0


def count_distinct_operators(start_time=None, end_time=None):
    """统计时间范围内的独立操作人数。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT COUNT(DISTINCT operator) AS total FROM t_operation_log WHERE 1=1"
        + where
    )
    rows = execute_query(sql, tuple(params))
    return rows[0]["total"] if rows else 0


def count_by_type(start_time=None, end_time=None):
    """按操作类型统计日志数量，返回 [{operation_type, cnt}]（按数量降序）。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT operation_type, COUNT(*) AS cnt FROM t_operation_log WHERE 1=1"
        + where
        + " GROUP BY operation_type ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def count_by_operator(start_time=None, end_time=None):
    """按操作人统计日志数量，返回 [{operator, cnt}]（按数量降序）。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT operator, COUNT(*) AS cnt FROM t_operation_log WHERE 1=1"
        + where
        + " GROUP BY operator ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def count_by_hour(start_time=None, end_time=None):
    """按小时（0~23）统计日志数量，返回 [{hour, cnt}]；缺失小时由 service 补零。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT HOUR(created_at) AS hour, COUNT(*) AS cnt "
        "FROM t_operation_log WHERE 1=1"
        + where
        + " GROUP BY HOUR(created_at) ORDER BY hour"
    )
    return execute_query(sql, tuple(params))


def count_by_day(start_time=None, end_time=None):
    """按日统计日志数量，返回 [{day, cnt}]，用于审计趋势。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT DATE_FORMAT(created_at, '%%Y-%%m-%%d') AS day, COUNT(*) AS cnt "
        "FROM t_operation_log WHERE 1=1"
        + where
        + " GROUP BY DATE_FORMAT(created_at, '%%Y-%%m-%%d') ORDER BY day"
    )
    return execute_query(sql, tuple(params))


def find_login_failed_by_operator(start_time=None, end_time=None, threshold=3):
    """统计登录失败次数达到阈值（含）的操作人，返回 [{operator, cnt, last_time}]。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    params.append(threshold)
    sql = (
        "SELECT operator, COUNT(*) AS cnt, MAX(created_at) AS last_time "
        "FROM t_operation_log WHERE operation_type = 'login_failed'"
        + where
        + " GROUP BY operator HAVING COUNT(*) >= %s ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def find_forbidden_by_operator(start_time=None, end_time=None):
    """统计越权访问尝试，返回 [{operator, cnt, last_time}]。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT operator, COUNT(*) AS cnt, MAX(created_at) AS last_time "
        "FROM t_operation_log WHERE operation_type = 'forbidden_access'"
        + where
        + " GROUP BY operator ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def find_sensitive_ops_by_operator(start_time=None, end_time=None, types=()):
    """统计敏感权限操作（如重置密码、新增/修改账号），返回 [{operator, cnt, last_time}]。

    IN 列表的占位符按 types 长度生成，业务取值只进入 params，不拼接进 SQL。
    """
    if not types:
        return []
    params = []
    placeholders = ", ".join(["%s"] * len(types))
    params.extend(types)
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT operator, COUNT(*) AS cnt, MAX(created_at) AS last_time "
        "FROM t_operation_log WHERE operation_type IN ("
        + placeholders
        + ")"
        + where
        + " GROUP BY operator ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def find_night_ops_by_operator(
    start_time=None, end_time=None, start_hour=0, end_hour=5
):
    """统计非工作时段（默认 0:00~5:59）的操作，返回 [{operator, cnt, last_time}]。"""
    params = [start_hour, end_hour]
    where = _time_clause("created_at", start_time, end_time, params)
    where += _append_tenant(params)
    sql = (
        "SELECT operator, COUNT(*) AS cnt, MAX(created_at) AS last_time "
        "FROM t_operation_log WHERE HOUR(created_at) BETWEEN %s AND %s"
        + where
        + " GROUP BY operator ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))
