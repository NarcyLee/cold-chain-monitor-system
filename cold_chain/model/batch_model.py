"""生鲜批次与流转记录数据访问。

看板只读查询（状态分布、状态时间线）也集中在本模块，遵循"数据访问集中在
model 层"的分层约定；所有查询均参数化，复用 t_batch 的 idx_status_created
与 t_transfer_record 的 idx_batch_created 索引，不改变三态枚举、不新增流转业务。
"""

from common.enums import BatchStatus, TransferType
from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update, transaction

_LIST_COLUMNS = "id, batch_no, product_name, status, created_by, created_at"

# 流转操作类型 → 流转后所处的批次状态（仅供看板时间线展示，与 batch_service 的
# 流转校验保持同一映射口径；枚举成员为 str 混入，统一取 .value 落库/展示）
_TRANSFER_TO_STATUS = {
    TransferType.INBOUND.value: BatchStatus.IN_STORAGE.value,
    TransferType.OUTBOUND.value: BatchStatus.IN_TRANSIT.value,
}


def _build_where(filters):
    """按批次编号、品名、状态与创建时间段构造参数化 WHERE。

    时间条件为可选扩展，供报表按时间范围筛选批次使用；列表接口不传该参数时
    行为与原实现完全一致。
    """
    clauses = []
    params = []
    if not filters:
        enterprise_id = get_current_enterprise_id()
        if enterprise_id is None:
            return "", params
        return " WHERE enterprise_id = %s", [enterprise_id]
    if filters.get("batch_no"):
        clauses.append("batch_no LIKE %s")
        params.append("%" + str(filters["batch_no"]) + "%")
    if filters.get("product_name"):
        clauses.append("product_name LIKE %s")
        params.append("%" + str(filters["product_name"]) + "%")
    if filters.get("status"):
        clauses.append("status = %s")
        params.append(filters["status"])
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


def get_batch_by_no(batch_no):
    """按批次编号查询，溯源主入口；租户上下文非空时限定本企业批次。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_batch WHERE batch_no = %s" + clause,
        tuple([batch_no] + extra),
    )
    return rows[0] if rows else None


def get_batch_by_id(batch_id):
    """按主键查询批次；租户上下文非空时限定本企业批次。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_batch WHERE id = %s" + clause, tuple([batch_id] + extra)
    )
    return rows[0] if rows else None


def _paged(filters, page, page_size, total_only=False):
    """分页查询或计数，共用筛选条件。"""
    where, params = _build_where(filters)
    if total_only:
        rows = execute_query(
            "SELECT COUNT(*) AS total FROM t_batch" + where, tuple(params)
        )
        return rows[0]["total"] if rows else 0
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_batch"
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_batches(filters, page, page_size):
    """分页查询批次列表。"""
    return _paged(filters, page, page_size)


def list_batches_total(filters):
    """批次总数，供分页控件使用。"""
    return _paged(filters, 1, 1, total_only=True)


def insert_batch(data):
    """新建批次，初始状态 new，可携带品类与阈值覆盖信息。

    覆盖字段缺省写入 NULL，表示交由三级优先级解析；保留兼容：旧调用方仅传
    batch_no/product_name/status/created_by 时，用 data.get 取空值即可。
    """
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_batch "
        "(batch_no, product_name, category, template_id, "
        "override_temp_upper, override_temp_lower, "
        "override_humidity_upper, override_humidity_lower, status, created_by"
        + col_sql
        + ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s"
        + ph_sql
        + ")",
        (
            data["batch_no"],
            data["product_name"],
            data.get("category"),
            data.get("template_id"),
            data.get("override_temp_upper"),
            data.get("override_temp_lower"),
            data.get("override_humidity_upper"),
            data.get("override_humidity_lower"),
            data["status"],
            data["created_by"],
        )
        + tuple(extra),
    )


def update_batch_status(batch_id, status):
    """推进批次状态；租户上下文非空时限定本企业批次。"""
    clause, extra = tenant_clause()
    return execute_update(
        "UPDATE t_batch SET status = %s WHERE id = %s" + clause,
        tuple([status, batch_id] + extra),
    )


def insert_transfer(data):
    """写入流转记录，自动写入当前租户企业 ID。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_transfer_record (batch_no, operation_type, location, vehicle_id, operator"
        + col_sql
        + ") VALUES (%s, %s, %s, %s, %s"
        + ph_sql
        + ")",
        (
            data["batch_no"],
            data["operation_type"],
            data.get("location"),
            data.get("vehicle_id"),
            data["operator"],
        )
        + tuple(extra),
    )


def list_transfers(batch_no, start_time=None, end_time=None):
    """查询批次流转记录，可选按记录时间范围筛选（报表场景）。"""
    clauses = ["batch_no = %s"]
    params = [batch_no]
    if start_time:
        clauses.append("created_at >= %s")
        params.append(start_time)
    if end_time:
        clauses.append("created_at <= %s")
        params.append(end_time)
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    return execute_query(
        "SELECT * FROM t_transfer_record WHERE "
        + " AND ".join(clauses)
        + " ORDER BY created_at",
        tuple(params),
    )


def transfer_with_status(batch_id, status, transfer_data):
    """事务：同时更新批次状态并写入流转记录（租户上下文非空时自动归属企业）。"""
    clause, extra = tenant_clause()
    col_sql, ph_sql, insert_extra = tenant_insert()
    return transaction(
        [
            (
                "UPDATE t_batch SET status = %s WHERE id = %s" + clause,
                tuple([status, batch_id] + extra),
            ),
            (
                "INSERT INTO t_transfer_record (batch_no, operation_type, location, vehicle_id, operator"
                + col_sql
                + ") VALUES (%s, %s, %s, %s, %s"
                + ph_sql
                + ")",
                (
                    transfer_data["batch_no"],
                    transfer_data["operation_type"],
                    transfer_data.get("location"),
                    transfer_data.get("vehicle_id"),
                    transfer_data["operator"],
                )
                + tuple(insert_extra),
            ),
        ]
    )


def dispatch_with_route(batch_id, status, transfer_data):
    """出库调度事务：更新批次状态 + 写入关联车辆与运输路线的流转记录。

    与 transfer_with_status 并列保留（后者语义与既有测试完全不变），仅本流水线
    调度使用；route_id 为可空外键，未走调度流程的旧出库记录保持 NULL。
    """
    clause, extra = tenant_clause()
    col_sql, ph_sql, insert_extra = tenant_insert()
    return transaction(
        [
            (
                "UPDATE t_batch SET status = %s WHERE id = %s" + clause,
                tuple([status, batch_id] + extra),
            ),
            (
                "INSERT INTO t_transfer_record "
                "(batch_no, operation_type, location, vehicle_id, operator, route_id"
                + col_sql
                + ") VALUES (%s, %s, %s, %s, %s, %s"
                + ph_sql
                + ")",
                (
                    transfer_data["batch_no"],
                    transfer_data["operation_type"],
                    transfer_data.get("location"),
                    transfer_data.get("vehicle_id"),
                    transfer_data["operator"],
                    transfer_data.get("route_id"),
                )
                + tuple(insert_extra),
            ),
        ]
    )


def get_latest_outbound_transfer(batch_no):
    """查询批次最新一条出库流转记录（含车辆与路线），用于签收定位在运绑定。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_transfer_record "
        "WHERE batch_no = %s AND operation_type = %s"
        + clause
        + " ORDER BY id DESC LIMIT 1",
        tuple([batch_no, TransferType.OUTBOUND.value] + extra),
    )
    return rows[0] if rows else None


# -------------------- 生命周期看板只读查询 --------------------


def count_by_status():
    """按状态分组统计批次数量，供看板状态分布卡片与图表使用。

    仅做聚合，不筛选、不改变任何业务状态。复用 idx_status_created 索引；
    以字典返回，缺失的状态由 service 层补零，保证看板三态齐全。
    """
    clause, extra = tenant_clause()
    where = " WHERE 1=1" + clause if clause else ""
    rows = execute_query(
        "SELECT status, COUNT(*) AS count FROM t_batch" + where + " GROUP BY status",
        tuple(extra),
    )
    return {row["status"]: row["count"] for row in rows}


def list_timeline(batch_no, start_time=None, end_time=None):
    """批次状态时间线：新建事件 + 各次流转事件，按时间升序合并。

    数据来源均为既有表（t_batch.created_at 为新建事件，t_transfer_record 为
    入库/出库事件），不新增表、不改变三态、不写入任何记录。可选时间范围用于
    看板按时间段过滤时间线。每条事件统一字段：time / type / status / location /
    operator / vehicle_id，便于前端直接渲染为竖向时间轴。
    """
    batch = get_batch_by_no(batch_no)
    events = []
    if batch:
        created_at = batch.get("created_at")
        # 新建事件仅在落入时间范围时保留
        if _in_range(created_at, start_time, end_time):
            events.append(
                {
                    "time": created_at,
                    "type": "new",
                    "status": BatchStatus.NEW.value,
                    "location": None,
                    "operator": batch.get("created_by"),
                    "vehicle_id": None,
                }
            )
    for record in list_transfers(batch_no, start_time, end_time):
        op_type = record.get("operation_type")
        events.append(
            {
                "time": record.get("created_at"),
                "type": op_type,
                "status": _TRANSFER_TO_STATUS.get(op_type, op_type),
                "location": record.get("location"),
                "operator": record.get("operator"),
                "vehicle_id": record.get("vehicle_id"),
            }
        )
    events.sort(key=lambda event: event["time"] or "")
    return events


def _in_range(moment, start_time, end_time):
    """判断时间点是否落在可选闭区间内；任一界限为空则视为不受该界限约束。"""
    if not moment:
        return False
    if start_time and moment < start_time:
        return False
    if end_time and moment > end_time:
        return False
    return True
