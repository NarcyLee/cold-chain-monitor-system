"""冷库档案与冷链车辆档案数据访问：只封装 t_cold_storage / t_vehicle 读写。"""

from common.constants import BATCH_STATUS_IN_TRANSIT, TRANSFER_INBOUND, TRANSFER_OUTBOUND
from model.db import execute_query, execute_update

COLD_COLUMNS = ("code", "name", "category", "alarm_upper", "hysteresis_lower",
                "humidity_upper", "humidity_lower", "remark")
VEHICLE_COLUMNS = ("plate_no", "carrier", "vehicle_type", "alarm_upper", "hysteresis_lower",
                   "humidity_upper", "humidity_lower", "remark")


# ---------------- 冷库档案 ----------------

def get_cold_storage_by_id(archive_id):
    """按主键查询冷库档案。"""
    rows = execute_query("SELECT * FROM t_cold_storage WHERE id = %s", (archive_id,))
    return rows[0] if rows else None


def get_cold_storage_by_code(code):
    """按冷库编号查询，判重用。"""
    rows = execute_query("SELECT * FROM t_cold_storage WHERE code = %s", (code,))
    return rows[0] if rows else None


def list_cold_storages(filters, page, page_size):
    """分页查询冷库档案。"""
    # TODO: 按 filters 构造参数化 WHERE 与 LIMIT
    return []


def insert_cold_storage(data):
    """新增冷库档案。"""
    return execute_update(
        "INSERT INTO t_cold_storage (code, name, category, alarm_upper, hysteresis_lower, "
        "humidity_upper, humidity_lower, remark) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        tuple(data.get(col) for col in COLD_COLUMNS),
    )


def update_cold_storage(archive_id, fields):
    """修改冷库档案。"""
    # TODO: 按 fields 动态构造参数化 SET 子句
    return 0


# ---------------- 冷链车辆档案 ----------------

def get_vehicle_by_id(vehicle_id):
    """按主键查询车辆档案。"""
    rows = execute_query("SELECT * FROM t_vehicle WHERE id = %s", (vehicle_id,))
    return rows[0] if rows else None


def get_vehicle_by_plate(plate_no):
    """按车牌查询，判重用。"""
    rows = execute_query("SELECT * FROM t_vehicle WHERE plate_no = %s", (plate_no,))
    return rows[0] if rows else None


def list_vehicles(filters, page, page_size):
    """分页查询车辆档案。"""
    # TODO: 按 filters 构造参数化 WHERE 与 LIMIT
    return []


def insert_vehicle(data):
    """新增冷链车辆档案。"""
    return execute_update(
        "INSERT INTO t_vehicle (plate_no, carrier, vehicle_type, alarm_upper, hysteresis_lower, "
        "humidity_upper, humidity_lower, remark) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        tuple(data.get(col) for col in VEHICLE_COLUMNS),
    )


def update_vehicle(vehicle_id, fields):
    """修改冷链车辆档案。"""
    # TODO: 按 fields 动态构造参数化 SET 子句
    return 0


# ---------------- 阈值来源 ----------------

def get_archive_profile(batch_no):
    """按批次阶段从档案表读取阈值，供滞环判定使用。

    仓储段取冷库档案（入库记录 location 关联），
    转运段取出库绑定车辆档案（vehicle_id 关联）；均从档案表读，不硬编码。
    """
    batch_rows = execute_query(
        "SELECT status FROM t_batch WHERE batch_no = %s", (batch_no,))
    if not batch_rows:
        return None

    if batch_rows[0]["status"] == BATCH_STATUS_IN_TRANSIT:
        rows = execute_query(
            "SELECT v.alarm_upper AS temp_upper, v.hysteresis_lower AS temp_lower, "
            "v.humidity_upper, v.humidity_lower "
            "FROM t_transfer_record tr JOIN t_vehicle v ON tr.vehicle_id = v.id "
            "WHERE tr.batch_no = %s AND tr.operation_type = %s "
            "ORDER BY tr.created_at DESC LIMIT 1",
            (batch_no, TRANSFER_OUTBOUND))
    else:
        rows = execute_query(
            "SELECT c.alarm_upper AS temp_upper, c.hysteresis_lower AS temp_lower, "
            "c.humidity_upper, c.humidity_lower "
            "FROM t_transfer_record tr JOIN t_cold_storage c ON tr.location = c.name "
            "WHERE tr.batch_no = %s AND tr.operation_type = %s "
            "ORDER BY tr.created_at DESC LIMIT 1",
            (batch_no, TRANSFER_INBOUND))

    return rows[0] if rows else None
