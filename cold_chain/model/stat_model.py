"""统计报表数据访问层：基于现有表做只读聚合查询。

设计要点：
1. 不新建数据表——统计报表全部来自 t_batch / t_alarm / t_quality_check /
   t_env_data / t_cold_storage 等现有表的聚合，复用既有索引；
2. 全部参数化查询，禁止字符串拼接；时间范围可选，用 WHERE 1=1 + 动态追加条件；
3. 只提供聚合只读方法，不写库，不改变任何业务数据；
4. 查询结果按维度分组返回字典列表，由 service 层做口径归一化与补零。

统计维度与现有表字段对齐：
- 品类维度：t_batch.category
- 冷库维度：t_batch 入库存活位置来自 t_transfer_record.location（仓储段）
- 状态维度：t_batch.status（三态，不改动枚举）
- 时间维度：t_batch.created_at / t_alarm.triggered_at / t_env_data.recorded_at
"""

from common.tenant import get_current_enterprise_id
from model.db import execute_query


def _tenant_where(alias=""):
    """按当前租户上下文返回追加条件与参数；无上下文返回空。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        return "", []
    column = "%s.enterprise_id" % alias if alias else "enterprise_id"
    return " AND %s = %%s" % column, [enterprise_id]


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


def count_batches_by_status(start_time=None, end_time=None):
    """按批次状态统计数量，返回 [{status, count}]（含三态，缺失状态由 service 补零）。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT status, COUNT(*) AS cnt FROM t_batch WHERE 1=1"
        + where
        + " GROUP BY status"
    )
    return execute_query(sql, tuple(params))


def count_batches_by_category(start_time=None, end_time=None):
    """按品类统计批次数量，返回 [{category, count}]；品类为空归入'未分类'。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT COALESCE(category, '未分类') AS category, COUNT(*) AS cnt "
        "FROM t_batch WHERE 1=1"
        + where
        + " GROUP BY COALESCE(category, '未分类') ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def count_batches_by_cold_storage(start_time=None, end_time=None):
    """按入库冷库统计批次数量，取每个批次最近一次入库的 location 作为冷库归属。

    复用 t_transfer_record（operation_type=inbound），按 batch_no 取最新一条入库记录；
    纯只读聚合，不新增字段、不改原始表。
    """
    params = []
    where = _time_clause("b.created_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where("b")
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT COALESCE(t.location, '未登记') AS cold_storage, COUNT(*) AS cnt "
        "FROM t_batch b "
        "LEFT JOIN t_transfer_record t ON t.id = ("
        "  SELECT t2.id FROM t_transfer_record t2 "
        "  WHERE t2.batch_no = b.batch_no AND t2.operation_type = 'inbound' "
        "  ORDER BY t2.created_at DESC, t2.id DESC LIMIT 1"
        ") "
        "WHERE 1=1" + where + " "
        "GROUP BY COALESCE(t.location, '未登记') ORDER BY cnt DESC"
    )
    return execute_query(sql, tuple(params))


def count_alarms_by_type(start_time=None, end_time=None):
    """按告警类型统计告警数量，返回 [{alarm_type, count}]。"""
    params = []
    where = _time_clause("triggered_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT alarm_type, COUNT(*) AS cnt FROM t_alarm WHERE 1=1"
        + where
        + " GROUP BY alarm_type"
    )
    return execute_query(sql, tuple(params))


def count_alarms_by_status(start_time=None, end_time=None):
    """按告警处理状态统计数量，返回 [{status, count}]（pending/confirmed）。"""
    params = []
    where = _time_clause("triggered_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT status, COUNT(*) AS cnt FROM t_alarm WHERE 1=1"
        + where
        + " GROUP BY status"
    )
    return execute_query(sql, tuple(params))


def count_quality_by_result(start_time=None, end_time=None):
    """按质检结论统计数量，返回 [{result, count}]。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT result, COUNT(*) AS cnt FROM t_quality_check WHERE 1=1"
        + where
        + " GROUP BY result"
    )
    return execute_query(sql, tuple(params))


def avg_env_by_batch(start_time=None, end_time=None):
    """计算温湿度总体均值与极值，返回单行聚合结果。"""
    params = []
    where = _time_clause("recorded_at", start_time, end_time, params)
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        where += (
            " AND (enterprise_id = %s OR batch_no IN "
            "(SELECT batch_no FROM t_batch WHERE enterprise_id = %s))"
        )
        params.extend([enterprise_id, enterprise_id])
    sql = (
        "SELECT AVG(temperature) AS avg_temp, AVG(humidity) AS avg_humidity, "
        "MAX(temperature) AS max_temp, MIN(temperature) AS min_temp, "
        "COUNT(*) AS samples FROM t_env_data WHERE 1=1" + where
    )
    rows = execute_query(sql, tuple(params))
    return rows[0] if rows else {}


def count_daily_trend(start_time=None, end_time=None):
    """按日统计批次新建数，返回 [{day, count}]，用于趋势图。"""
    params = []
    where = _time_clause("created_at", start_time, end_time, params)
    tenant_where, tenant_params = _tenant_where()
    where += tenant_where
    params.extend(tenant_params)
    sql = (
        "SELECT DATE_FORMAT(created_at, '%%Y-%%m-%%d') AS day, COUNT(*) AS cnt "
        "FROM t_batch WHERE 1=1" + where + " "
        "GROUP BY DATE_FORMAT(created_at, '%%Y-%%m-%%d') ORDER BY day"
    )
    return execute_query(sql, tuple(params))
