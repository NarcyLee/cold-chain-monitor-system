"""运输路线相关 DTO：新增路线与路线状态更新。"""

from common.enums import RouteStatus
from common.exception import RouteStatusError, ValidationError
from common.validators import optional_text, require_length, require_one_of
from dto.base import BaseDTO


class RouteCreateDTO(BaseDTO):
    """新增路线：批次编号、起点、终点必填；途经点/计划时间/备注可选。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", min_len=1, max_len=64)
        origin = require_length(data.get("origin"), "起点", min_len=1, max_len=128)
        destination = require_length(
            data.get("destination"), "终点", min_len=1, max_len=128
        )
        planned_departure = optional_text(data.get("planned_departure"), max_len=32)
        planned_arrival = optional_text(data.get("planned_arrival"), max_len=32)
        if (
            planned_departure
            and planned_arrival
            and planned_arrival < planned_departure
        ):
            raise ValidationError("计划到达时间不能早于计划发车时间")
        return cls(
            {
                "batch_no": batch_no,
                "origin": origin,
                "destination": destination,
                "waypoints": optional_text(data.get("waypoints"), max_len=512),
                "planned_departure": planned_departure,
                "planned_arrival": planned_arrival,
                "remark": optional_text(data.get("remark"), max_len=255),
            }
        )


class RouteStatusDTO(BaseDTO):
    """更新路线状态：只允许 planned / in_progress / completed。"""

    def __init__(self, status):
        self.status = status

    @classmethod
    def parse(cls, data):
        status = require_one_of(
            data.get("status"),
            "路线状态",
            [RouteStatus.PLANNED, RouteStatus.IN_PROGRESS, RouteStatus.COMPLETED],
            error_factory=RouteStatusError,
        )
        return cls(status)
