"""统计报表查询 DTO：时间范围与统计维度入参校验。

分层职责：DTO 只校验入参合法性；时间归一化复用 ReportQueryDTO 的同一套口径
（多种时间写法归一为 DATETIME 字符串、起始不得晚于结束），不重复实现时间解析。
统计只读，不改变任何业务状态。
"""

from common.validators import optional_text, require_one_of
from dto.base import BaseDTO
from dto.report_dto import ReportQueryDTO

# 支持的分组维度白名单：与 stat_bp 接口暴露的维度一一对应
_DIMENSIONS = (
    "batch_status",
    "category",
    "cold_storage",
    "alarm_type",
    "quality_result",
    "daily_trend",
)


class StatQueryDTO(BaseDTO):
    """统计查询条件：起止时间可选，分组维度可选且须在白名单内。"""

    def __init__(self, start_time, end_time, dimension):
        self.start_time = start_time
        self.end_time = end_time
        self.dimension = dimension

    @classmethod
    def parse(cls, data):
        base = ReportQueryDTO.from_dict(data)
        dimension = optional_text(data.get("dimension"), max_len=32)
        if dimension:
            dimension = require_one_of(dimension, "统计维度", _DIMENSIONS)
        return cls(base.start_time, base.end_time, dimension)
