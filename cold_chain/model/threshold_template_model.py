"""品类阈值模板数据访问：只封装 t_threshold_template 读写。"""

from common.tenant import get_current_enterprise_id, tenant_insert
from model.db import execute_query, execute_update

TEMPLATE_COLUMNS = (
    "category",
    "alarm_upper",
    "hysteresis_lower",
    "humidity_upper",
    "humidity_lower",
    "remark",
)


def get_template_by_category(category):
    """按品类查询模板；租户上下文非空时兼容历史共享模板（enterprise_id 为空）。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        rows = execute_query(
            "SELECT * FROM t_threshold_template WHERE category = %s", (category,)
        )
    else:
        rows = execute_query(
            "SELECT * FROM t_threshold_template WHERE category = %s "
            "AND (enterprise_id = %s OR enterprise_id IS NULL)",
            (category, enterprise_id),
        )
    return rows[0] if rows else None


def get_template_by_id(template_id):
    """按主键查询模板。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        rows = execute_query(
            "SELECT * FROM t_threshold_template WHERE id = %s", (template_id,)
        )
    else:
        rows = execute_query(
            "SELECT * FROM t_threshold_template WHERE id = %s "
            "AND (enterprise_id = %s OR enterprise_id IS NULL)",
            (template_id, enterprise_id),
        )
    return rows[0] if rows else None


def list_templates(page, page_size):
    """分页查询模板列表。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        return execute_query(
            "SELECT * FROM t_threshold_template ORDER BY id DESC LIMIT %s OFFSET %s",
            (page_size, (page - 1) * page_size),
        )
    return execute_query(
        "SELECT * FROM t_threshold_template "
        "WHERE enterprise_id = %s OR enterprise_id IS NULL "
        "ORDER BY id DESC LIMIT %s OFFSET %s",
        (enterprise_id, page_size, (page - 1) * page_size),
    )


def list_templates_total():
    """模板总数，供分页控件使用。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        rows = execute_query("SELECT COUNT(*) AS total FROM t_threshold_template")
    else:
        rows = execute_query(
            "SELECT COUNT(*) AS total FROM t_threshold_template "
            "WHERE enterprise_id = %s OR enterprise_id IS NULL",
            (enterprise_id,),
        )
    return rows[0]["total"] if rows else 0


def insert_template(data):
    """新增模板。"""
    col_sql, ph_sql, extra = tenant_insert()
    return execute_update(
        "INSERT INTO t_threshold_template "
        "(category, alarm_upper, hysteresis_lower, humidity_upper, humidity_lower, remark, created_by"
        + col_sql
        + ") VALUES (%s, %s, %s, %s, %s, %s, %s"
        + ph_sql
        + ")",
        tuple(data.get(col) for col in TEMPLATE_COLUMNS)
        + (data.get("created_by"),)
        + tuple(extra),
    )


def update_template(template_id, fields):
    """修改模板：仅更新白名单字段，参数化构造 SET 子句。"""
    items = {key: value for key, value in fields.items() if key in TEMPLATE_COLUMNS}
    if not items:
        return 0
    assignments = ", ".join(key + " = %s" for key in items)
    params = list(items.values()) + [template_id]
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is not None:
        params.append(enterprise_id)
        return execute_update(
            "UPDATE t_threshold_template SET "
            + assignments
            + " WHERE id = %s AND (enterprise_id = %s OR enterprise_id IS NULL)",
            tuple(params),
        )
    return execute_update(
        "UPDATE t_threshold_template SET " + assignments + " WHERE id = %s",
        tuple(params),
    )
