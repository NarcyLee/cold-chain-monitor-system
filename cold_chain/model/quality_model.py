"""质检单数据访问：允许多次提交，溯源取最新一条。"""

from model.db import execute_query, execute_update


def insert_quality_check(data):
    """存档质检结果。"""
    return execute_update(
        "INSERT INTO t_quality_check (batch_no, result, remark, inspector) "
        "VALUES (%s, %s, %s, %s)",
        (data["batch_no"], data["result"], data.get("remark"), data["inspector"]),
    )


def list_quality_checks(filters, page, page_size):
    """分页查询质检单。"""
    # TODO: 按 filters 构造参数化 WHERE 与 LIMIT
    return []


def get_latest_quality_check(batch_no):
    """按 created_at 倒序取最新一条作为当前结论。"""
    rows = execute_query(
        "SELECT * FROM t_quality_check WHERE batch_no = %s "
        "ORDER BY created_at DESC LIMIT 1",
        (batch_no,),
    )
    return rows[0] if rows else None
