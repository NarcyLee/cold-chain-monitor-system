"""温湿度时序数据访问：原始数据只读，仅仿真脚本写入。

写入用 INSERT IGNORE + 联合唯一索引兜底重复上报幂等；查询按批次与时间段参数化。
"""

from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update

_QUERY_COLUMNS = "id, batch_no, temperature, humidity, recorded_at, source"


def _build_where(batch_no, start_time, end_time):
    """构造按批次与时间段筛选的参数化 WHERE。"""
    clauses = ["batch_no = %s"]
    params = [batch_no]
    if start_time:
        clauses.append("recorded_at >= %s")
        params.append(start_time)
    if end_time:
        clauses.append("recorded_at <= %s")
        params.append(end_time)
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append(
            "(enterprise_id = %s OR batch_no IN "
            "(SELECT batch_no FROM t_batch WHERE enterprise_id = %s))"
        )
        params.extend([enterprise_id, enterprise_id])
    return " WHERE " + " AND ".join(clauses), params


def insert_env_records(records):
    """批量写入仿真数据；(batch_no, recorded_at) 重复时忽略，返回实际写入条数。"""
    count = 0
    for record in records:
        col_sql, ph_sql, extra = tenant_insert()
        affected = execute_update(
            "INSERT IGNORE INTO t_env_data "
            "(batch_no, temperature, humidity, recorded_at, source"
            + col_sql
            + ") VALUES (%s, %s, %s, %s, %s"
            + ph_sql
            + ")",
            (
                record["batch_no"],
                record["temperature"],
                record["humidity"],
                record["recorded_at"],
                record["source"],
            )
            + tuple(extra),
        )
        count += affected
    return count


def query_env_data(batch_no, start_time, end_time, page, page_size):
    """按批次与时间段查询，强制时间筛选避免全表扫描，按时间倒序分页。"""
    where, params = _build_where(batch_no, start_time, end_time)
    sql = (
        "SELECT "
        + _QUERY_COLUMNS
        + " FROM t_env_data"
        + where
        + " ORDER BY recorded_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def query_env_data_total(batch_no, start_time, end_time):
    """按相同条件统计总数，供分页控件使用。"""
    where, params = _build_where(batch_no, start_time, end_time)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_env_data" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def get_latest_env(batch_no):
    """最新一条采集值，供实时看板使用。"""
    clause, extra = tenant_clause()
    if clause:
        clause = (
            " AND (enterprise_id = %s OR batch_no IN "
            "(SELECT batch_no FROM t_batch WHERE enterprise_id = %s))"
        )
        extra = [extra[0], extra[0]]
    rows = execute_query(
        "SELECT "
        + _QUERY_COLUMNS
        + " FROM t_env_data WHERE batch_no = %s"
        + clause
        + " ORDER BY recorded_at DESC LIMIT 1",
        tuple([batch_no] + extra),
    )
    return rows[0] if rows else None


def get_recent_env(batch_no, limit):
    """最近若干条采集值，条数由配置传入。"""
    clause, extra = tenant_clause()
    if clause:
        clause = (
            " AND (enterprise_id = %s OR batch_no IN "
            "(SELECT batch_no FROM t_batch WHERE enterprise_id = %s))"
        )
        extra = [extra[0], extra[0]]
    return execute_query(
        "SELECT "
        + _QUERY_COLUMNS
        + " FROM t_env_data WHERE batch_no = %s"
        + clause
        + " ORDER BY recorded_at DESC LIMIT %s",
        tuple([batch_no] + extra + [limit]),
    )
