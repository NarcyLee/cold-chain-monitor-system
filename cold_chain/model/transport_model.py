"""运输路线数据访问：与转运批次绑定，支持按批次/状态筛选分页与状态更新。"""

from model.db import execute_query, execute_update

_COLUMNS = (
    "id, batch_no, origin, destination, waypoints, planned_departure, "
    "planned_arrival, status, remark, created_by, created_at"
)


def _build_where(filters):
    """按批次编号与状态构造参数化 WHERE。"""
    clauses = []
    params = []
    if not filters:
        return "", params
    if filters.get("batch_no"):
        clauses.append("batch_no = %s")
        params.append(filters["batch_no"])
    if filters.get("status"):
        clauses.append("status = %s")
        params.append(filters["status"])
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def insert_route(data):
    """新增运输路线，初始状态默认 planned。"""
    return execute_update(
        "INSERT INTO t_transport_route (batch_no, origin, destination, waypoints, "
        "planned_departure, planned_arrival, status, remark, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            data["batch_no"],
            data["origin"],
            data["destination"],
            data.get("waypoints"),
            data.get("planned_departure"),
            data.get("planned_arrival"),
            data.get("status", "planned"),
            data.get("remark"),
            data.get("created_by"),
        ),
    )


def get_route_by_id(route_id):
    """按主键查询路线。"""
    rows = execute_query(
        "SELECT " + _COLUMNS + " FROM t_transport_route WHERE id = %s", (route_id,)
    )
    return rows[0] if rows else None


def get_latest_route_by_batch(batch_no):
    """按批次编号取最新路线，用于新建后回查。"""
    rows = execute_query(
        "SELECT "
        + _COLUMNS
        + " FROM t_transport_route WHERE batch_no = %s ORDER BY id DESC LIMIT 1",
        (batch_no,),
    )
    return rows[0] if rows else None


def list_routes(filters, page, page_size):
    """按批次/状态筛选，按创建倒序分页。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _COLUMNS
        + " FROM t_transport_route"
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_routes_total(filters):
    """按相同条件统计路线总数。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_transport_route" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def update_route_status(route_id, status):
    """更新路线状态。"""
    return execute_update(
        "UPDATE t_transport_route SET status = %s WHERE id = %s", (status, route_id)
    )
