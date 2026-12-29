"""设备维保工单 DTO（FR-22）：维保申请、审核（办结/驳回）与查询筛选的入参校验。

分层职责：DTO 只校验"入参是否合法"（必填、限长、类型、枚举白名单、时间格式），
业务规则（设备存在性、审核状态流转、下次校准时间先后、办结联动设备）由 service 层负责。
时间归一化复用 ReportQueryDTO 的 _normalize_time，保持同一逻辑仅一种实现。
"""

from common.constants import (
    MAINTENANCE_RESULTS,
    MAINTENANCE_REVIEW_TARGETS,
    MAINTENANCE_STATUS_COMPLETED,
    MAINTENANCE_STATUS_PENDING,
    MAINTENANCE_STATUS_REJECTED,
)
from common.exception import ValidationError
from common.validators import (
    optional_positive_int,
    optional_text,
    require_length,
    require_one_of,
    require_positive_int,
)
from dto.base import BaseDTO
from dto.report_dto import _normalize_time


def _require_time(value, field):
    """必填时间校验：复用统一时间归一化，缺失按 1001 处理。"""
    text = _normalize_time(value, field)
    if text is None:
        raise ValidationError(f"{field}不能为空")
    return text


class MaintenanceOrderCreateDTO(BaseDTO):
    """提交维保申请：关联设备与异常描述必填。

    操作员只能填写设备与异常描述，不能提交维保结果、维保内容或审核状态；
    申请人由 service 层取当前登录账号，审核状态固定为 pending（待审核）。
    """

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "equipment_id": require_positive_int(data.get("equipment_id"), "设备主键"),
            "issue": require_length(data.get("issue"), "异常描述", max_len=512),
        }
        return cls(values)


class MaintenanceOrderReviewDTO(BaseDTO):
    """管理员审核维保工单：办结（completed）或驳回（rejected）。

    办结须填写维保时间、维保人、维保内容、维保结果（pass/fail）、下次校准时间；
    驳回须填写审核意见；审核意见均可选（驳回时必填则由本 DTO 强制校验）。
    """

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        review_status = require_one_of(
            data.get("review_status"), "审核结果", MAINTENANCE_REVIEW_TARGETS
        )
        review_comment = optional_text(data.get("review_comment"), max_len=512)
        values = {"review_status": review_status, "review_comment": review_comment}
        if review_status == MAINTENANCE_STATUS_COMPLETED:
            values["maintenance_at"] = _require_time(data.get("maintenance_at"), "维保时间")
            values["maintainer"] = require_length(
                data.get("maintainer"), "维保人", max_len=64
            )
            values["content"] = require_length(data.get("content"), "维保内容", max_len=512)
            values["result"] = require_one_of(
                data.get("result"), "维保结果", MAINTENANCE_RESULTS
            )
            values["next_calibration_at"] = _require_time(
                data.get("next_calibration_at"), "下次校准时间"
            )
        elif not review_comment:
            raise ValidationError("驳回维保工单时必须填写审核意见")
        return cls(values)


class MaintenanceQueryDTO(BaseDTO):
    """工单列表筛选：设备主键、审核状态、维保结果、维保人、申请人均可选。"""

    def __init__(self, equipment_id, review_status, result, maintainer, applicant):
        self.equipment_id = equipment_id
        self.review_status = review_status
        self.result = result
        self.maintainer = maintainer
        self.applicant = applicant

    @classmethod
    def parse(cls, data):
        equipment_id = optional_positive_int(data.get("equipment_id"), "设备主键")
        review_status = optional_text(data.get("review_status"), max_len=16)
        if review_status:
            review_status = require_one_of(
                review_status,
                "审核状态",
                (
                    MAINTENANCE_STATUS_PENDING,
                    MAINTENANCE_STATUS_COMPLETED,
                    MAINTENANCE_STATUS_REJECTED,
                ),
            )
        result = optional_text(data.get("result"), max_len=16)
        if result:
            result = require_one_of(result, "维保结果", MAINTENANCE_RESULTS)
        maintainer = optional_text(data.get("maintainer"), max_len=64)
        applicant = optional_text(data.get("applicant"), max_len=64)
        return cls(equipment_id, review_status, result, maintainer, applicant)
