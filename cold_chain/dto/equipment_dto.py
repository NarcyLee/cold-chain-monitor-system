"""设备台账 DTO：新增/更新设备档案与查询筛选的入参校验。

分层职责：DTO 只校验"入参是否合法"（必填、限长、类型、枚举白名单），
业务规则（编号唯一、校准状态判定）由 service 层负责，二者不越界。
修改场景只提交部分字段，用 optional_* 校验，不把未提交字段误判为缺失。
"""

from common.enums import EquipmentStatus, EquipmentType
from common.validators import (
    optional_text,
    require_length,
    require_one_of,
    require_positive_int,
)
from dto.base import BaseDTO

# 枚举白名单（单一真源来自枚举）
_DEVICE_TYPES = [item.value for item in EquipmentType]
_DEVICE_STATUSES = [item.value for item in EquipmentStatus]


class EquipmentCreateDTO(BaseDTO):
    """新增设备：编号、名称、类型必填，校准周期正整数，其余可选。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "code": require_length(data.get("code"), "设备编号", max_len=64),
            "name": require_length(data.get("name"), "设备名称", max_len=128),
            "device_type": require_one_of(
                data.get("device_type"), "设备类型", _DEVICE_TYPES
            ),
            "location": optional_text(data.get("location"), max_len=128),
            "zone": optional_text(data.get("zone"), max_len=64),
            "supplier": optional_text(data.get("supplier"), max_len=128),
            "calibrate_cycle_days": require_positive_int(
                data.get("calibrate_cycle_days", 365), "校准周期"
            ),
            "last_calibrated_at": optional_text(
                data.get("last_calibrated_at"), max_len=32
            ),
            "maintenance_record": optional_text(
                data.get("maintenance_record"), max_len=512
            ),
            "current_batch_no": optional_text(data.get("current_batch_no"), max_len=64),
            "status": require_one_of(
                data.get("status", EquipmentStatus.ACTIVE.value),
                "设备状态",
                _DEVICE_STATUSES,
            ),
            "remark": optional_text(data.get("remark"), max_len=255),
        }
        return cls(values)


class EquipmentUpdateDTO(BaseDTO):
    """修改设备：所有字段可选，仅校验已提交字段的合法性。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {}
        if "name" in data:
            values["name"] = require_length(data.get("name"), "设备名称", max_len=128)
        if "device_type" in data:
            values["device_type"] = require_one_of(
                data.get("device_type"), "设备类型", _DEVICE_TYPES
            )
        for key, label, max_len in (
            ("location", "安装位置", 128),
            ("zone", "所属库区", 64),
            ("supplier", "供应商", 128),
            ("maintenance_record", "维保记录", 512),
            ("current_batch_no", "绑定批次", 64),
            ("remark", "备注", 255),
        ):
            if key in data:
                values[key] = optional_text(data.get(key), max_len=max_len)
        if "calibrate_cycle_days" in data:
            values["calibrate_cycle_days"] = require_positive_int(
                data.get("calibrate_cycle_days"), "校准周期"
            )
        if "last_calibrated_at" in data:
            values["last_calibrated_at"] = optional_text(
                data.get("last_calibrated_at"), max_len=32
            )
        if "status" in data:
            values["status"] = require_one_of(
                data.get("status"), "设备状态", _DEVICE_STATUSES
            )
        return cls(values)
