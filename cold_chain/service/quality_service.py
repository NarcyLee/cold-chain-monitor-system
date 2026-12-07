"""质检服务：提交结果、备注强制校验、存档查询。"""

from common.constants import ALARM_STATUS_PENDING, RESULT_PASS
from common.exception import QualityRemarkRequiredError
from model import alert_model, quality_model
from service.log_service import write_log


def validate_quality_remark(batch_no, result, remark):
    """存在未处理告警且判合格时备注必填，否则抛 5001。"""
    if result == RESULT_PASS and alert_model.has_pending_alarm(batch_no):
        if not remark or not remark.strip():
            raise QualityRemarkRequiredError()
    return True


def submit_quality_check(data, inspector):
    """校验通过后存档；同一批次允许多次提交，溯源取最新一条。"""
    validate_quality_remark(data["batch_no"], data["result"], data.get("remark"))
    payload = dict(data, inspector=inspector)
    quality_model.insert_quality_check(payload)
    write_log(inspector, "quality_check", data["batch_no"], "")
    return payload


def list_quality_checks(filters, page, page_size):
    """质检单查询。"""
    return quality_model.list_quality_checks(filters, page, page_size)


def get_current_quality_check(batch_no):
    """当前质检结论：取最新一条。"""
    return quality_model.get_latest_quality_check(batch_no)
