"""操作日志数据访问：只追加不删除。"""

from model.db import execute_query, execute_update


def insert_log(operator, operation_type, content, ip):
    """写入操作日志，记录操作人、时间、类型、内容、IP。"""
    return execute_update(
        "INSERT INTO t_operation_log (operator, operation_type, content, ip) "
        "VALUES (%s, %s, %s, %s)",
        (operator, operation_type, content, ip),
    )


def query_logs(filters, page, page_size):
    """按操作人、类型、关键字、时间范围检索，按时间倒序。"""
    # TODO: 按 filters 构造参数化 WHERE 与 LIMIT
    return []
