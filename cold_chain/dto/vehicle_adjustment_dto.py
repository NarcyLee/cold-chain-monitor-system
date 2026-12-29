"""车辆温湿度调节申请 DTO：目标温湿度区间四值必填 + 可选关联批次与备注。

复用 common/validators.py 统一校验；目标区间滞环关系（L < H）由 service 复用
archive_service.validate_threshold_group 校验，保证与档案阈值口径一致。
"""

from common.validators import (
    optional_positive_int,
    optional_text,
    require_number,
    require_positive_int,
)
from dto.base import BaseDTO


class VehicleAdjustmentCreateDTO(BaseDTO):
    """提交车辆温湿度调节申请：车辆主键 + 目标温湿度区间（四项必填）。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        return cls(
            {
                "vehicle_id": require_positive_int(data.get("vehicle_id"), "调节车辆"),
                "batch_id": optional_positive_int(data.get("batch_id"), "关联批次"),
                "target_temp_lower": require_number(
                    data.get("target_temp_lower"), "目标温度滞环下限"
                ),
                "target_temp_upper": require_number(
                    data.get("target_temp_upper"), "目标温度告警上限"
                ),
                "target_humidity_lower": require_number(
                    data.get("target_humidity_lower"), "目标湿度滞环下限"
                ),
                "target_humidity_upper": require_number(
                    data.get("target_humidity_upper"), "目标湿度告警上限"
                ),
                "remark": optional_text(data.get("remark"), max_len=255),
            }
        )


class VehicleAdjustmentQueryDTO(BaseDTO):
    """调节申请列表查询：可选 status 过滤。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        return cls({"status": optional_text(data.get("status"), max_len=16)})
