"""日志服务：统一写入与检索，业务模块不自行拼接日志格式。"""

from model import log_model


def write_log(operator, operation_type, content, ip):
    """记录关键行为，失败不阻断主业务。"""
    return log_model.insert_log(operator, operation_type, content, ip)


def query_logs(filters, page, page_size):
    """日志检索，只读不可删除。"""
    return log_model.query_logs(filters, page, page_size)
