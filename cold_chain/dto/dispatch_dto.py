"""批次流转流水线相关 DTO：出库调度（车辆 + 路线绑定）与签收。

仅用于本次新增的调度/签收接口，不改动既有 BatchOutboundDTO 等 DTO 的
校验口径与既有接口行为；复用 common/validators.py 的统一校验函数。
"""

from common.validators import (
    optional_number,
    optional_positive_int,
    optional_text,
    require_length,
    require_positive_int,
)
from dto.base import BaseDTO


class DispatchDTO(BaseDTO):
    """出库调度：按车牌号（plate_no）或车辆主键（vehicle_id，兼容旧调用）绑定车辆
    + 运输路线起点/终点（必填）+ 途经点（可选）。

    车牌号优先：提供 plate_no 时按本企业空闲车辆档案解析，不再要求 vehicle_id；
    未提供 plate_no 时沿用原 vehicle_id 正整数校验，保证既有接口行为不变。
    """

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        plate_no = optional_text(data.get("plate_no"), max_len=32)
        if plate_no:
            vehicle_id = None
        else:
            vehicle_id = require_positive_int(data.get("vehicle_id"), "分配车辆")
        return cls(
            {
                "plate_no": plate_no,
                "vehicle_id": vehicle_id,
                "origin": require_length(
                    data.get("origin"), "起点", min_len=1, max_len=128
                ),
                "destination": require_length(
                    data.get("destination"), "终点", min_len=1, max_len=128
                ),
                "waypoints": optional_text(data.get("waypoints"), max_len=512),
                "location": optional_text(data.get("location"), max_len=128),
            }
        )


class VehicleFilterDTO(BaseDTO):
    """空闲车辆温湿度区间筛选参数（均可选，缺省返回全部本企业空闲车辆）。

    - batch_id：按批次生效温湿度区间（批次覆盖 → 品类模板 → 档案兜底）筛选适合车辆；
    - temp_lower / temp_upper、humidity_lower / humidity_upper：手动指定货物要求的
      温湿度区间，优先于 batch_id；允许只给单侧边界。

    匹配口径为「车辆运行温湿度带 ⊆ 货物要求区间」（不过冷也不过热），
    车辆运行带取车辆档案的 [hysteresis_lower, alarm_upper] 与 [humidity_lower, humidity_upper]。
    """

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        return cls(
            {
                "batch_id": optional_positive_int(data.get("batch_id"), "批次"),
                "temp_lower": optional_number(data.get("temp_lower"), "温度下限"),
                "temp_upper": optional_number(data.get("temp_upper"), "温度上限"),
                "humidity_lower": optional_number(data.get("humidity_lower"), "湿度下限"),
                "humidity_upper": optional_number(data.get("humidity_upper"), "湿度上限"),
            }
        )


class SignOffDTO(BaseDTO):
    """签收：可选备注（用于操作日志留痕）。"""

    def __init__(self, remark):
        self.remark = remark

    @classmethod
    def parse(cls, data):
        return cls(optional_text(data.get("remark"), max_len=255))
