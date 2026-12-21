"""审计分析查询 DTO：时间范围与分组维度入参校验。

分层职责：DTO 只校验入参合法性；时间归一化复用 ReportQueryDTO 的同一套口径
（多种时间写法归一为 DATETIME 字符串、起始不得晚于结束），不重复实现时间解析。
审计分析只读，不修改 t_operation_log 的任何记录。
"""

from common.validators import optional_text, require_one_of
from dto.base import BaseDTO
from dto.report_dto import ReportQueryDTO

# 支持的分组维度白名单：与 audit_bp 接口暴露的维度一一对应
_DIMENSIONS = ("operation_type", "operator", "hour", "day")


class AuditQueryDTO(BaseDTO):
    """审计查询条件：起止时间可选，分组维度可选且须在白名单内。"""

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
