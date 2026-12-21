"""告警记录数据访问：温度与湿度告警按 alarm_type 区分。"""

from model.db import execute_query, execute_update

_LIST_COLUMNS = (
    "id, batch_no, alarm_type, trigger_value, threshold, status, "
    "triggered_at, confirmed_by, confirmed_at"
)


def _build_where(filters):
    """按状态、批次、告警类型构造参数化 WHERE。"""
    clauses = []
    params = []
    if not filters:
        return "", params
    if filters.get("status"):
        clauses.append("status = %s")
        params.append(filters["status"])
    if filters.get("batch_no"):
        clauses.append("batch_no = %s")
        params.append(filters["batch_no"])
    if filters.get("alarm_type"):
        clauses.append("alarm_type = %s")
        params.append(filters["alarm_type"])
    # 触发时间段为报表导出的可选条件，告警列表接口不传时不改变原行为
    if filters.get("start_time"):
        clauses.append("triggered_at >= %s")
        params.append(filters["start_time"])
    if filters.get("end_time"):
        clauses.append("triggered_at <= %s")
        params.append(filters["end_time"])
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def insert_alarm(data):
    """触发时新增告警记录，写入指标快照值。"""
    return execute_update(
        "INSERT INTO t_alarm (batch_no, alarm_type, trigger_value, threshold, status) "
        "VALUES (%s, %s, %s, %s, %s)",
        (
            data["batch_no"],
            data["alarm_type"],
            data["trigger_value"],
            data["threshold"],
            data["status"],
        ),
    )


def get_alarm_by_id(alarm_id):
    """按主键查询告警。"""
    rows = execute_query("SELECT * FROM t_alarm WHERE id = %s", (alarm_id,))
    return rows[0] if rows else None


def get_latest_alarm(batch_no, alarm_type):
    """按批次与类型取最新告警，用于状态机初始化。"""
    rows = execute_query(
        "SELECT * FROM t_alarm WHERE batch_no = %s AND alarm_type = %s "
        "ORDER BY triggered_at DESC LIMIT 1",
        (batch_no, alarm_type),
    )
    return rows[0] if rows else None


def list_alarms(filters, page, page_size):
    """按状态、批次、告警类型筛选，按触发时间倒序分页。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_alarm"
        + where
        + " ORDER BY triggered_at DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_alarms_total(filters):
    """按相同条件统计告警总数。"""
    where, params = _build_where(filters)
    rows = execute_query("SELECT COUNT(*) AS total FROM t_alarm" + where, tuple(params))
    return rows[0]["total"] if rows else 0


def has_pending_alarm(batch_no):
    """是否存在未处理告警，供质检备注规则校验。"""
    rows = execute_query(
        "SELECT 1 FROM t_alarm WHERE batch_no = %s AND status = %s LIMIT 1",
        (batch_no, "pending"),
    )
    return bool(rows)


def confirm_alarm(alarm_id, operator):
    """原子确认：WHERE 带 status 条件，受影响行数为 0 表示已被确认。"""
    return execute_update(
        "UPDATE t_alarm SET status = %s, confirmed_by = %s, confirmed_at = NOW() "
        "WHERE id = %s AND status = %s",
        ("confirmed", operator, alarm_id, "pending"),
    )
