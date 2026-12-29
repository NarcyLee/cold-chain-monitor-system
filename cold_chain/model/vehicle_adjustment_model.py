"""车辆温湿度调节申请单 model：参数化查询，租户上下文非空时自动过滤。

仅新增表 t_vehicle_adjustment 的读写方法，不改动既有 model 函数；
调节中的车辆通过 has_adjusting() / adjusting_vehicle_ids() 供出库与空闲车辆查询过滤。
"""

from common.constants import VEHICLE_ADJUST_ADJUSTING
from common.tenant import tenant_clause, tenant_insert
from model.db import execute_query, execute_update, transaction

_COLUMNS = (
    "id, vehicle_id, batch_id, target_temp_lower, target_temp_upper, "
    "target_humidity_lower, target_humidity_upper, status, applicant, "
    "completed_by, remark, created_at, completed_at, enterprise_id"
)


def insert_adjustment(data):
    """新增调节申请单（status 默认 adjusting）；租户上下文自动写入企业归属。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_vehicle_adjustment (vehicle_id, batch_id, "
        "target_temp_lower, target_temp_upper, target_humidity_lower, "
        "target_humidity_upper, status, applicant, remark"
        + col_sql
        + ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s"
        + ph_sql
        + ")",
        (
            data["vehicle_id"],
            data.get("batch_id"),
            data["target_temp_lower"],
            data["target_temp_upper"],
            data["target_humidity_lower"],
            data["target_humidity_upper"],
            data["status"],
            data.get("applicant"),
            data.get("remark"),
        )
        + tuple(extra),
    )


def get_adjustment_by_id(adjustment_id):
    """按主键查询本企业调节申请单；不属于本企业返回 None。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT " + _COLUMNS + " FROM t_vehicle_adjustment WHERE id = %s" + clause,
        tuple([adjustment_id] + extra),
    )
    return rows[0] if rows else None


def has_adjusting(vehicle_id):
    """判断车辆是否存在调节中的申请单。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT id FROM t_vehicle_adjustment "
        "WHERE vehicle_id = %s AND status = %s" + clause + " LIMIT 1",
        tuple([vehicle_id, VEHICLE_ADJUST_ADJUSTING] + extra),
    )
    return bool(rows)


def adjusting_vehicle_ids():
    """返回本企业全部调节中的车辆主键集合，供空闲车辆列表过滤。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT DISTINCT vehicle_id FROM t_vehicle_adjustment "
        "WHERE status = %s" + clause,
        tuple([VEHICLE_ADJUST_ADJUSTING] + extra),
    )
    return {r["vehicle_id"] for r in rows}


def list_adjustments(status=None, page=1, page_size=10):
    """分页查询本企业调节申请单（倒序）。"""
    clause, extra = tenant_clause()
    where = " WHERE status = %s" + clause
    params = [status] + extra if status else extra
    if not status:
        where = (" WHERE " + clause[len(" AND ") :]) if clause else ""
        params = list(extra)
    rows = execute_query(
        "SELECT "
        + _COLUMNS
        + " FROM t_vehicle_adjustment"
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s",
        tuple(params + [page_size, (page - 1) * page_size]),
    )
    return rows


def list_adjustments_total(status=None):
    """调节申请单总数，供分页。"""
    clause, extra = tenant_clause()
    where = " WHERE status = %s" + clause
    params = [status] + extra if status else extra
    if not status:
        where = (" WHERE " + clause[len(" AND ") :]) if clause else ""
        params = list(extra)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_vehicle_adjustment" + where,
        tuple(params),
    )
    return rows[0]["total"] if rows else 0


def complete_adjustment(adjustment_id, vehicle_id, vehicle_fields, operator):
    """事务：更新车辆档案阈值 + 将调节单置 completed（仅 adjusting 可完成）。"""
    clause, extra = tenant_clause()
    set_sql = ", ".join("%s = %%s" % k for k in vehicle_fields)
    params_update = list(vehicle_fields.values())
    return transaction(
        [
            (
                "UPDATE t_vehicle SET " + set_sql + " WHERE id = %s" + clause,
                tuple(params_update + [vehicle_id] + extra),
            ),
            (
                "UPDATE t_vehicle_adjustment SET status = %s, completed_by = %s, "
                "completed_at = NOW() WHERE id = %s AND status = %s" + clause,
                tuple(
                    ["completed", operator, adjustment_id, VEHICLE_ADJUST_ADJUSTING]
                    + extra
                ),
            ),
        ]
    )
