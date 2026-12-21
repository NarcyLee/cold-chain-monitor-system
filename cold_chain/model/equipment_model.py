"""冷链设备台账数据访问：档案 CRUD、分页筛选、校准到期与采集质量统计。

分层职责：本模块只做参数化 SQL 与行→字典映射，不含业务规则（编号唯一校验、
校准状态判定等由 service 层负责）。不改动 t_env_data 核心表：设备与批次的
关联通过 t_equipment.current_batch_no 冗余字段表达，溯源按 batch_no 反查。
"""

from model.db import execute_query, execute_update

# 列表展示字段：不含维保记录等大文本，避免列表接口返回冗余内容
_LIST_COLUMNS = (
    "id, code, name, device_type, location, zone, supplier, "
    "calibrate_cycle_days, last_calibrated_at, current_batch_no, status, "
    "created_at"
)


def _build_where(filters):
    """按编号、名称、类型、状态、绑定批次构造参数化 WHERE，返回 (sql, params)。"""
    clauses = []
    params = []
    if not filters:
        return "", params
    if filters.get("code"):
        clauses.append("code LIKE %s")
        params.append("%" + str(filters["code"]) + "%")
    if filters.get("name"):
        clauses.append("name LIKE %s")
        params.append("%" + str(filters["name"]) + "%")
    if filters.get("device_type"):
        clauses.append("device_type = %s")
        params.append(filters["device_type"])
    if filters.get("status"):
        clauses.append("status = %s")
        params.append(filters["status"])
    if filters.get("batch_no"):
        clauses.append("current_batch_no = %s")
        params.append(filters["batch_no"])
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def get_equipment_by_id(equipment_id):
    """按主键查询设备。"""
    rows = execute_query("SELECT * FROM t_equipment WHERE id = %s", (equipment_id,))
    return rows[0] if rows else None


def get_equipment_by_code(code):
    """按设备编号查询，编号唯一校验与判重用。"""
    rows = execute_query("SELECT * FROM t_equipment WHERE code = %s", (code,))
    return rows[0] if rows else None


def list_equipment(filters, page, page_size):
    """分页查询设备台账，按 id 倒序。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_equipment"
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_equipment_total(filters):
    """按相同条件统计设备总数，供分页控件使用。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_equipment" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def insert_equipment(data):
    """新增设备档案，返回受影响行数。"""
    return execute_update(
        "INSERT INTO t_equipment "
        "(code, name, device_type, location, zone, supplier, "
        "calibrate_cycle_days, last_calibrated_at, maintenance_record, "
        "current_batch_no, status, remark, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            data["code"],
            data["name"],
            data["device_type"],
            data.get("location"),
            data.get("zone"),
            data.get("supplier"),
            data["calibrate_cycle_days"],
            data.get("last_calibrated_at"),
            data.get("maintenance_record"),
            data.get("current_batch_no"),
            data["status"],
            data.get("remark"),
            data.get("created_by"),
        ),
    )


def update_equipment(equipment_id, fields):
    """按传入字段更新设备档案；fields 由 service 层过滤白名单后传入。

    使用参数化SET子句，字段名来自 service 白名单（非用户输入直拼），值全部参数化。
    """
    allowed = (
        "name",
        "device_type",
        "location",
        "zone",
        "supplier",
        "calibrate_cycle_days",
        "last_calibrated_at",
        "maintenance_record",
        "current_batch_no",
        "status",
        "remark",
    )
    items = {k: v for k, v in fields.items() if k in allowed}
    if not items:
        return 0
    set_sql = ", ".join("%s = %%s" % key for key in items)
    params = list(items.values()) + [equipment_id]
    return execute_update(
        "UPDATE t_equipment SET " + set_sql + " WHERE id = %s", tuple(params)
    )


def list_due_for_calibration(days_ahead):
    """查询未来 days_ahead 天内校准到期的在用设备，按到期时间升序。

    到期计算：last_calibrated_at + calibrate_cycle_days <= NOW() + days_ahead。
    从未校准的设备（last_calibrated_at 为空）不纳入，交由 service 层单独提示。
    """
    return execute_query(
        "SELECT id, code, name, last_calibrated_at, calibrate_cycle_days, "
        "DATE_ADD(last_calibrated_at, INTERVAL calibrate_cycle_days DAY) AS due_at "
        "FROM t_equipment "
        "WHERE status = 'active' AND last_calibrated_at IS NOT NULL "
        "AND DATE_ADD(last_calibrated_at, INTERVAL calibrate_cycle_days DAY) "
        "<= DATE_ADD(NOW(), INTERVAL %s DAY) "
        "ORDER BY due_at",
        (days_ahead,),
    )


def list_by_batch(batch_no):
    """按绑定批次反查设备，供溯源展示该批次由哪些设备采集。"""
    return execute_query(
        "SELECT " + _LIST_COLUMNS + " FROM t_equipment "
        "WHERE current_batch_no = %s ORDER BY id",
        (batch_no,),
    )


def collection_quality(device_type=None):
    """采集质量统计：按设备关联批次聚合 t_env_data 的样本数与温湿度波动。

    通过 current_batch_no 把设备与温湿度数据关联（不修改 t_env_data 表结构）。
    未绑定批次的设备样本数计 0，便于前端展示"无采集数据"。
    """
    params = []
    where = ""
    if device_type:
        where = " WHERE e.device_type = %s"
        params.append(device_type)
    return execute_query(
        "SELECT e.id, e.code, e.name, e.device_type, e.status, "
        "COUNT(d.id) AS sample_count, "
        "MIN(d.recorded_at) AS first_recorded_at, "
        "MAX(d.recorded_at) AS last_recorded_at "
        "FROM t_equipment e "
        "LEFT JOIN t_env_data d ON d.batch_no = e.current_batch_no " + where + " "
        "GROUP BY e.id, e.code, e.name, e.device_type, e.status "
        "ORDER BY sample_count DESC, e.id",
        tuple(params),
    )
