"""设备维保工单数据访问（FR-22）：工单 CRUD、分页筛选与设备联动回写。

分层职责：本模块只做参数化 SQL 与行→字典映射，不含业务规则（审核状态流转、
下次校准时间先后、设备联动判定等由 service 层负责）。维保工单独立存于
t_maintenance_order，与 t_equipment.maintenance_record 摘要字段明确区分，互不覆盖。
"""

from common.tenant import get_current_enterprise_id, tenant_clause, tenant_insert
from model.db import execute_query, execute_update

# 列表展示字段：含申请信息、审核信息与办结维保明细
_LIST_COLUMNS = (
    "id, equipment_id, issue, applicant, review_status, reviewer, review_comment, "
    "reviewed_at, maintenance_at, maintainer, content, result, next_calibration_at, "
    "created_at"
)

# 允许更新的字段白名单（审核状态流转由 service 层控制）
_UPDATABLE = (
    "equipment_id",
    "issue",
    "applicant",
    "review_status",
    "reviewer",
    "review_comment",
    "reviewed_at",
    "maintenance_at",
    "maintainer",
    "content",
    "result",
    "next_calibration_at",
)


def _build_where(filters):
    """按设备主键、审核状态、维保结果、维保人、申请人构造参数化 WHERE。"""
    clauses = []
    params = []
    if not filters:
        enterprise_id = get_current_enterprise_id()
        if enterprise_id is None:
            return "", params
        return " WHERE enterprise_id = %s", [enterprise_id]
    if filters.get("equipment_id") not in (None, ""):
        clauses.append("equipment_id = %s")
        params.append(filters["equipment_id"])
    if filters.get("review_status"):
        clauses.append("review_status = %s")
        params.append(filters["review_status"])
    if filters.get("result"):
        clauses.append("result = %s")
        params.append(filters["result"])
    if filters.get("maintainer"):
        clauses.append("maintainer LIKE %s")
        params.append("%" + str(filters["maintainer"]) + "%")
    if filters.get("applicant"):
        clauses.append("applicant LIKE %s")
        params.append("%" + str(filters["applicant"]) + "%")
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        clauses.append("enterprise_id = %s")
        params.append(enterprise_id)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def get_order_by_id(order_id):
    """按主键查询维保工单。"""
    clause, extra = tenant_clause()
    rows = execute_query(
        "SELECT * FROM t_maintenance_order WHERE id = %s" + clause,
        tuple([order_id] + extra),
    )
    return rows[0] if rows else None


def list_orders(filters, page, page_size):
    """分页查询维保工单，按 id 倒序。"""
    where, params = _build_where(filters)
    sql = (
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_maintenance_order"
        + where
        + " ORDER BY id DESC LIMIT %s OFFSET %s"
    )
    params.extend([page_size, (page - 1) * page_size])
    return execute_query(sql, tuple(params))


def list_orders_total(filters):
    """按相同条件统计工单总数，供分页控件使用。"""
    where, params = _build_where(filters)
    rows = execute_query(
        "SELECT COUNT(*) AS total FROM t_maintenance_order" + where, tuple(params)
    )
    return rows[0]["total"] if rows else 0


def list_by_equipment(equipment_id):
    """按设备主键查询全部工单，按维保时间倒序，供设备详情与联动检查。"""
    clause, extra = tenant_clause()
    return execute_query(
        "SELECT "
        + _LIST_COLUMNS
        + " FROM t_maintenance_order WHERE equipment_id = %s"
        + clause
        + " ORDER BY maintenance_at DESC, id DESC",
        tuple([equipment_id] + extra),
    )


def insert_order(data):
    """新增维保申请工单（待审核），返回受影响行数。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_maintenance_order "
        "(equipment_id, issue, applicant, review_status"
        + col_sql
        + ") VALUES (%s, %s, %s, %s"
        + ph_sql
        + ")",
        (
            data["equipment_id"],
            data["issue"],
            data["applicant"],
            data["review_status"],
        )
        + tuple(extra),
    )


def update_order(order_id, fields):
    """按传入字段更新工单；fields 由 service 层过滤白名单后传入。

    使用参数化 SET 子句，字段名来自本模块白名单（非用户输入直拼），
    值全部参数化，杜绝 SQL 注入。
    """
    items = {k: v for k, v in fields.items() if k in _UPDATABLE}
    if not items:
        return 0
    set_sql = ", ".join("%s = %%s" % key for key in items)
    params = list(items.values()) + [order_id]
    clause, extra = tenant_clause()
    params.extend(extra)
    return execute_update(
        "UPDATE t_maintenance_order SET " + set_sql + " WHERE id = %s" + clause,
        tuple(params),
    )
