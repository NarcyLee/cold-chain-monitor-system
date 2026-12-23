"""设备维保工单 DTO（FR-22）：新增/修改工单与查询筛选的入参校验。

分层职责：DTO 只校验"入参是否合法"（必填、限长、类型、枚举白名单、时间格式），
业务规则（设备存在性、下次校准时间先后、完成维保联动设备）由 service 层负责。
时间归一化复用 ReportQueryDTO 的 _normalize_time，保持同一逻辑仅一种实现。
"""

from common.constants import MAINTENANCE_RESULTS, MAINTENANCE_STATUSES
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
    """新增维保工单：设备、维保时间、维保人、内容、结果、下次校准时间必填，状态默认 completed。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "equipment_id": require_positive_int(data.get("equipment_id"), "设备主键"),
            "maintenance_at": _require_time(data.get("maintenance_at"), "维保时间"),
            "maintainer": require_length(data.get("maintainer"), "维保人", max_len=64),
            "content": require_length(data.get("content"), "维保内容", max_len=512),
            "result": require_one_of(data.get("result"), "维保结果", MAINTENANCE_RESULTS),
            "next_calibration_at": _require_time(
                data.get("next_calibration_at"), "下次校准时间"
            ),
            "status": require_one_of(
                data.get("status", MAINTENANCE_STATUSES[1]),
                "工单状态",
                MAINTENANCE_STATUSES,
            ),
        }
        return cls(values)


class MaintenanceOrderUpdateDTO(BaseDTO):
    """修改维保工单：所有字段可选，仅校验已提交字段的合法性。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {}
        if "equipment_id" in data:
            values["equipment_id"] = require_positive_int(
                data.get("equipment_id"), "设备主键"
            )
        if "maintenance_at" in data:
            values["maintenance_at"] = _require_time(data.get("maintenance_at"), "维保时间")
        if "maintainer" in data:
            values["maintainer"] = require_length(
                data.get("maintainer"), "维保人", max_len=64
            )
        if "content" in data:
            values["content"] = require_length(data.get("content"), "维保内容", max_len=512)
        if "result" in data:
            values["result"] = require_one_of(
                data.get("result"), "维保结果", MAINTENANCE_RESULTS
            )
        if "next_calibration_at" in data:
            values["next_calibration_at"] = _require_time(
                data.get("next_calibration_at"), "下次校准时间"
            )
        if "status" in data:
            values["status"] = require_one_of(
                data.get("status"), "工单状态", MAINTENANCE_STATUSES
            )
        return cls(values)


class MaintenanceQueryDTO(BaseDTO):
    """工单列表筛选：设备主键、状态、结果、维保人均可选。"""

    def __init__(self, equipment_id, status, result, maintainer):
        self.equipment_id = equipment_id
        self.status = status
        self.result = result
        self.maintainer = maintainer

    @classmethod
    def parse(cls, data):
        equipment_id = optional_positive_int(data.get("equipment_id"), "设备主键")
        status = optional_text(data.get("status"), max_len=16)
        if status:
            status = require_one_of(status, "工单状态", MAINTENANCE_STATUSES)
        result = optional_text(data.get("result"), max_len=16)
        if result:
            result = require_one_of(result, "维保结果", MAINTENANCE_RESULTS)
        maintainer = optional_text(data.get("maintainer"), max_len=64)
        return cls(equipment_id, status, result, maintainer)
