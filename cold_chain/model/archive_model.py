"""冷库档案与冷链车辆档案数据访问：只封装 t_cold_storage / t_vehicle 读写。"""

from common.constants import (
    BATCH_STATUS_IN_TRANSIT,
    TRANSFER_INBOUND,
    TRANSFER_OUTBOUND,
    VEHICLE_ADJUST_ADJUSTING,
    VEHICLE_STATUS_IDLE,
    VEHICLE_STATUS_TRANSPORTING,
)
from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update

COLD_COLUMNS = (
    "code",
    "name",
    "category",
    "alarm_upper",
    "hysteresis_lower",
    "humidity_upper",
    "humidity_lower",
    "remark",
)
VEHICLE_COLUMNS = (
    "plate_no",
    "carrier",
    "vehicle_type",
    "alarm_upper",
    "hysteresis_lower",
    "humidity_upper",
    "humidity_lower",
    "remark",
)


def _dynamic_update(table, archive_id, fields, allowed):
    """按字段白名单构造参数化 SET 子句，防止非法字段拼入 SQL。"""
    items = {key: value for key, value in fields.items() if key in allowed}
    if not items:
        return 0
    assignments = ", ".join(key + " = %s" for key in items)
    params = list(items.values()) + [archive_id]
    clause, extra = tenant_clause()
    params.extend(extra)
    return execute_update(
        "UPDATE " + table + " SET " + assignments + " WHERE id = %s" + clause,
        tuple(params),
    )


def _paged(table, column, keyword, page, page_size, total_only=False):
    """档案分页查询或计数：按编号/车牌模糊筛选。"""
    clauses = []
    params = []
    if keyword:
        clauses.append(column + " LIKE %s")
        params.append("%" + str(keyword) + "%")
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    if total_only:
        rows = execute_query(
            "SELECT COUNT(*) AS total FROM " + table + where, tuple(params)
        )
        return rows[0]["total"] if rows else 0
    # 车辆列表额外返回 status（idle/transporting），供车辆档案页展示空闲/运输状态
    if table == "t_cold_storage":
        select_columns = COLD_COLUMNS
    else:
        select_columns = VEHICLE_COLUMNS + ("status",)
    sql = (
        "SELECT id, "
        + ", ".join(select_columns)
        + " FROM "
        + table
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


# ---------------- 冷库档案 ----------------


def get_cold_storage_by_id(archive_id):
    """按主键查询冷库档案。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_cold_storage WHERE id = %s" + clause,
        tuple([archive_id] + extra),
    )
    return rows[0] if rows else None


def get_cold_storage_by_code(code):
    """按冷库编号查询，判重用。"""
    rows = execute_query("SELECT * FROM t_cold_storage WHERE code = %s", (code,))
    return rows[0] if rows else None


def list_cold_storages(filters, page, page_size):
    """分页查询冷库档案。"""
    keyword = filters.get("code") if filters else None
    return _paged("t_cold_storage", "code", keyword, page, page_size)


def list_cold_storages_total(filters):
    """冷库档案总数。"""
    keyword = filters.get("code") if filters else None
    return _paged("t_cold_storage", "code", keyword, 1, 1, total_only=True)


def insert_cold_storage(data):
    """新增冷库档案。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_cold_storage (code, name, category, alarm_upper, hysteresis_lower, "
        "humidity_upper, humidity_lower, remark" + col_sql + ") "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s" + ph_sql + ")",
        tuple(data.get(col) for col in COLD_COLUMNS) + tuple(extra),
    )


def update_cold_storage(archive_id, fields):
    """修改冷库档案。"""
    return _dynamic_update("t_cold_storage", archive_id, fields, COLD_COLUMNS)


# ---------------- 冷链车辆档案 ----------------


def get_vehicle_by_id(vehicle_id):
    """按主键查询车辆档案。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_vehicle WHERE id = %s" + clause,
        tuple([vehicle_id] + extra),
    )
    return rows[0] if rows else None


def get_vehicle_by_plate(plate_no):
    """按车牌查询，判重用。"""
    rows = execute_query("SELECT * FROM t_vehicle WHERE plate_no = %s", (plate_no,))
    return rows[0] if rows else None


def get_vehicle_by_plate_in_tenant(plate_no):
    """按车牌查询本企业车辆档案；租户上下文非空时自动过滤，跨企业返回 None。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_vehicle WHERE plate_no = %s" + clause,
        tuple([plate_no] + extra),
    )
    return rows[0] if rows else None


def list_vehicles(filters, page, page_size):
    """分页查询冷链车辆档案。"""
    keyword = filters.get("plate_no") if filters else None
    return _paged("t_vehicle", "plate_no", keyword, page, page_size)


def list_vehicles_total(filters):
    """车辆档案总数。"""
    keyword = filters.get("plate_no") if filters else None
    return _paged("t_vehicle", "plate_no", keyword, 1, 1, total_only=True)


def insert_vehicle(data):
    """新增冷链车辆档案。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_vehicle (plate_no, carrier, vehicle_type, alarm_upper, hysteresis_lower, "
        "humidity_upper, humidity_lower, remark" + col_sql + ") "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s" + ph_sql + ")",
        tuple(data.get(col) for col in VEHICLE_COLUMNS) + tuple(extra),
    )


def update_vehicle(vehicle_id, fields):
    """修改冷链车辆档案。"""
    return _dynamic_update("t_vehicle", vehicle_id, fields, VEHICLE_COLUMNS)


# ---------------- 车辆状态（批次流转流水线） ----------------


# 调节中的车辆不可出库：以 NOT EXISTS 排除存在 adjusting 调节单的车辆
_ADJUSTING_GUARD = (
    " AND NOT EXISTS (SELECT 1 FROM t_vehicle_adjustment a "
    "WHERE a.vehicle_id = t_vehicle.id AND a.status = %s "
    "AND a.enterprise_id <=> t_vehicle.enterprise_id)"
)


def list_idle_vehicles():
    """查询本企业空闲车辆，供出库调度下拉与温湿度区间筛选；租户上下文非空时自动过滤。

    一并返回温湿度阈值四字段供区间匹配；排除存在调节中申请单的车辆
    （车辆温湿度调节完成前不可出库绑定）。
    """
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT id, plate_no, carrier, vehicle_type, status, "
        "alarm_upper, hysteresis_lower, humidity_upper, humidity_lower "
        "FROM t_vehicle WHERE status = %s" + clause + _ADJUSTING_GUARD + " ORDER BY id",
        tuple([VEHICLE_STATUS_IDLE] + extra + [VEHICLE_ADJUST_ADJUSTING]),
    )
    return rows


def get_idle_vehicle_by_plate(plate_no):
    """按车牌查询本企业空闲车辆（含温湿度阈值）；非空闲、调节中或不属于本企业返回 None。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT id, plate_no, carrier, vehicle_type, status, "
        "alarm_upper, hysteresis_lower, humidity_upper, humidity_lower "
        "FROM t_vehicle WHERE plate_no = %s AND status = %s"
        + clause
        + _ADJUSTING_GUARD,
        tuple([plate_no, VEHICLE_STATUS_IDLE] + extra + [VEHICLE_ADJUST_ADJUSTING]),
    )
    return rows[0] if rows else None


def get_idle_vehicle_by_id(vehicle_id):
    """按主键查询本企业空闲车辆；非空闲或不属于本企业返回 None。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT id, plate_no, carrier, vehicle_type, status FROM t_vehicle "
        "WHERE id = %s AND status = %s" + clause,
        tuple([vehicle_id, VEHICLE_STATUS_IDLE] + extra),
    )
    return rows[0] if rows else None


def set_vehicle_status(vehicle_id, status):
    """原子更新车辆状态（idle/transporting）；租户上下文非空时限定本企业。"""
    clause, extra = tenant_clause()
    return execute_update(
        "UPDATE t_vehicle SET status = %s WHERE id = %s" + clause,
        tuple([status, vehicle_id] + extra),
    )


def assign_vehicle(vehicle_id):
    """分配车辆：置为 transporting，仅当目前空闲时才更新，返回受影响行数。"""
    clause, extra = tenant_clause()
    return execute_update(
        "UPDATE t_vehicle SET status = %s WHERE id = %s AND status = %s" + clause,
        tuple([VEHICLE_STATUS_TRANSPORTING, vehicle_id, VEHICLE_STATUS_IDLE] + extra),
    )


def release_vehicle(vehicle_id):
    """签收完成释放车辆：置为 idle，仅当目前运输中时才更新，返回受影响行数。"""
    clause, extra = tenant_clause()
    return execute_update(
        "UPDATE t_vehicle SET status = %s WHERE id = %s AND status = %s" + clause,
        tuple([VEHICLE_STATUS_IDLE, vehicle_id, VEHICLE_STATUS_TRANSPORTING] + extra),
    )


def vehicle_has_in_transit_batch(vehicle_id):
    """判断车辆是否仍绑定某个在运批次（t_transfer_record 有该车辆且批次 in_transit）。

    作为"同一车辆同一时间只能绑定一个在运批次"的兜底校验，防止状态不同步时
    重复分配；租户上下文非空时限定本企业。
    """
    clause, extra = tenant_clause("tr")
    rows = execute_query(
        "SELECT tr.id FROM t_transfer_record tr "
        "JOIN t_batch b ON b.batch_no = tr.batch_no "
        "WHERE tr.vehicle_id = %s AND tr.operation_type = %s "
        "AND b.status = %s" + clause + " LIMIT 1",
        tuple([vehicle_id, TRANSFER_OUTBOUND, BATCH_STATUS_IN_TRANSIT] + extra),
    )
    return bool(rows)


# ---------------- 阈值来源 ----------------


def get_archive_profile(batch_no):
    """按批次阶段从档案表读取阈值，供滞环判定使用。

    仓储段取冷库档案（入库记录 location 关联），
    转运段取出库绑定车辆档案（vehicle_id 关联）；均从档案表读，不硬编码。
    """
    clause, extra = tenant_clause()
    batch_rows = execute_query(
        "SELECT status FROM t_batch WHERE batch_no = %s" + clause,
        tuple([batch_no] + extra),
    )
    if not batch_rows:
        return None

    if batch_rows[0]["status"] == BATCH_STATUS_IN_TRANSIT:
        rows = execute_query(
            "SELECT v.alarm_upper AS temp_upper, v.hysteresis_lower AS temp_lower, "
            "v.humidity_upper, v.humidity_lower "
            "FROM t_transfer_record tr JOIN t_vehicle v ON tr.vehicle_id = v.id "
            "WHERE tr.batch_no = %s AND tr.operation_type = %s "
            "ORDER BY tr.created_at DESC LIMIT 1",
            (batch_no, TRANSFER_OUTBOUND),
        )
    else:
        rows = execute_query(
            "SELECT c.alarm_upper AS temp_upper, c.hysteresis_lower AS temp_lower, "
            "c.humidity_upper, c.humidity_lower "
            "FROM t_transfer_record tr JOIN t_cold_storage c ON tr.location = c.name "
            "WHERE tr.batch_no = %s AND tr.operation_type = %s "
            "ORDER BY tr.created_at DESC LIMIT 1",
            (batch_no, TRANSFER_INBOUND),
        )

    return rows[0] if rows else None
