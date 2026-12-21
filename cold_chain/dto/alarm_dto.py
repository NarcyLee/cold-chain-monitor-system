"""告警相关 DTO。"""

from common.validators import optional_text, require_positive_int
from dto.base import BaseDTO


class AlarmConfirmDTO(BaseDTO):
    """告警确认：告警编号（必填正整数）+ 可选备注。"""

    def __init__(self, alarm_id, remark):
        self.alarm_id = alarm_id
        self.remark = remark

    @classmethod
    def parse(cls, data):
        alarm_id = require_positive_int(data.get("alarm_id"), "告警编号")
        remark = optional_text(data.get("remark"), max_len=200)
        return cls(alarm_id, remark)
