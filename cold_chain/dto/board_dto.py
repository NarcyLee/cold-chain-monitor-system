"""批次生命周期看板查询 DTO：看板列表筛选与时间线时间范围。

分层职责：DTO 只校验"入参是否合法"——状态取值须落在三态白名单、时间格式与
先后顺序沿用报表 DTO 的同一套口径（不重复实现时间解析），业务聚合仍由 service
层负责。看板只读，不改变任何业务状态。
"""

from common.enums import BatchStatus
from common.validators import optional_text, require_length, require_one_of
from dto.base import BaseDTO
from dto.report_dto import ReportQueryDTO

# 三态白名单（单一真源来自枚举）；空串与 None 表示"不按状态筛选"
_STATUS_VALUES = [status.value for status in BatchStatus]


class BoardQueryDTO(BaseDTO):
    """看板批次列表筛选：批次编号、品名、状态、起止时间均可选。

    时间归一化复用 ReportQueryDTO，保证与报表、日志的口径一致；status 通过
    require_one_of 限制为三态，非法取值由 DTO 抛 1001，不带入数据层。
    """

    def __init__(self, batch_no, product_name, status, start_time, end_time):
        self.batch_no = batch_no
        self.product_name = product_name
        self.status = status
        self.start_time = start_time
        self.end_time = end_time

    @classmethod
    def parse(cls, data):
        base = ReportQueryDTO.from_dict(data)
        status = optional_text(data.get("status"), max_len=32)
        if status:
            status = require_one_of(status, "状态", _STATUS_VALUES)
        product_name = optional_text(data.get("product_name"), max_len=128)
        return cls(base.batch_no, product_name, status, base.start_time, base.end_time)

    def to_filters(self):
        """转为 model 层可直接消费的筛选字典，键与 batch_model._build_where 对齐。"""
        return {
            "batch_no": self.batch_no,
            "product_name": self.product_name,
            "status": self.status,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }


class TimelineQueryDTO(BaseDTO):
    """单批次时间线查询：批次编号（必填）+ 可选起止时间。"""

    def __init__(self, batch_no, start_time, end_time):
        self.batch_no = batch_no
        self.start_time = start_time
        self.end_time = end_time

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", max_len=64)
        base = ReportQueryDTO.from_dict(
            {
                "start_time": data.get("start_time"),
                "end_time": data.get("end_time"),
            }
        )
        return cls(batch_no, base.start_time, base.end_time)
