"""档案（冷库 / 冷链车辆）相关 DTO：新增档案时统一校验必填与阈值数值。

说明：仅用于"新增"场景的全量字段校验；修改场景只提交部分字段，由
archive_service 的阈值组校验负责，避免把未提交字段误判为缺失。
"""

from common.validators import optional_text, require_length, require_number
from dto.base import BaseDTO


class ColdStorageDTO(BaseDTO):
    """新增冷库档案：编号、名称、品类、温度/湿度阈值、备注。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "code": require_length(data.get("code"), "冷库编号", min_len=1, max_len=32),
            "name": require_length(data.get("name"), "冷库名称", min_len=1, max_len=64),
            "category": optional_text(data.get("category"), max_len=32),
            "alarm_upper": require_number(data.get("alarm_upper"), "温度告警上限"),
            "hysteresis_lower": require_number(
                data.get("hysteresis_lower"), "温度滞环解除阈值"
            ),
            "humidity_upper": require_number(data.get("humidity_upper"), "湿度告警上限"),
            "humidity_lower": require_number(data.get("humidity_lower"), "湿度滞环解除阈值"),
            "remark": optional_text(data.get("remark"), max_len=255),
        }
        return cls(values)


class VehicleDTO(BaseDTO):
    """新增冷链车辆档案：车牌、承运商、车型、温度/湿度阈值、备注。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "plate_no": require_length(
                data.get("plate_no"), "车牌号", min_len=1, max_len=16
            ),
            "carrier": require_length(
                data.get("carrier"), "承运商", min_len=1, max_len=64
            ),
            "vehicle_type": optional_text(data.get("vehicle_type"), max_len=32),
            "alarm_upper": require_number(data.get("alarm_upper"), "温度告警上限"),
            "hysteresis_lower": require_number(
                data.get("hysteresis_lower"), "温度滞环解除阈值"
            ),
            "humidity_upper": require_number(data.get("humidity_upper"), "湿度告警上限"),
            "humidity_lower": require_number(data.get("humidity_lower"), "湿度滞环解除阈值"),
            "remark": optional_text(data.get("remark"), max_len=255),
        }
        return cls(values)
