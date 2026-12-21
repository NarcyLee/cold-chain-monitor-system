"""日志服务：统一写入与检索，业务模块不自行拼接日志格式。

对外检索时对来源 IP 做脱敏展示（保留网段、掩去主机段）；数据库仍保存完整
IP，审计脚本直接读取数据访问层，不受展示层脱敏影响。
"""

from common.exception import TimeRangeError
from common.masking import mask_log_rows
from model import log_model


def write_log(operator, operation_type, content, ip):
    """记录关键行为，失败不阻断主业务。"""
    return log_model.insert_log(operator, operation_type, content, ip)


def query_logs(filters, page, page_size):
    """日志检索，只读不可删除；时间范围非法抛 4002，返回结果脱敏 IP。"""
    start = filters.get("start_time") if filters else None
    end = filters.get("end_time") if filters else None
    if start and end and start > end:
        raise TimeRangeError("起始时间不能晚于结束时间")
    return mask_log_rows(log_model.query_logs(filters, page, page_size))


def query_logs_total(filters):
    """日志总数，供分页控件使用。"""
    return log_model.query_logs_total(filters)
