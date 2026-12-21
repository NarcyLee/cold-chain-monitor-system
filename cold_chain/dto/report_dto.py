"""报表导出 DTO：解析批次编号与时间范围，统一时间格式并校验先后顺序。

时间格式允许 ``YYYY-MM-DD``、``YYYY-MM-DD HH:MM``、``YYYY-MM-DD HH:MM:SS``
以及前端 ``datetime-local`` 控件产生的 ``YYYY-MM-DDTHH:MM``，解析后统一归一
为 ``YYYY-MM-DD HH:MM:SS``，便于与数据库 DATETIME 字段直接比较。
"""

import datetime

from common.exception import TimeRangeError
from common.validators import optional_text, require_length
from dto.base import BaseDTO

# 允许的时间输入格式，按"由精确到粗略"的顺序尝试
_TIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d",
)


def _normalize_time(value, field):
    """把多种时间写法归一化为 DATETIME 字符串；格式非法抛 4002。"""
    text = optional_text(value, max_len=32)
    if text is None:
        return None
    for fmt in _TIME_FORMATS:
        try:
            moment = datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
        # 以秒为粒度补齐，保证同一时刻的不同写法比较结果一致
        return moment.strftime("%Y-%m-%d %H:%M:%S")
    raise TimeRangeError(f"{field}格式非法，应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS")


class ReportQueryDTO(BaseDTO):
    """报表查询条件：批次与起止时间均可选，由服务层判断范围是否过大。"""

    def __init__(self, batch_no, start_time, end_time):
        self.batch_no = batch_no
        self.start_time = start_time
        self.end_time = end_time

    @classmethod
    def parse(cls, data):
        batch_no = optional_text(data.get("batch_no"), max_len=64)
        start_time = _normalize_time(data.get("start_time"), "起始时间")
        end_time = _normalize_time(data.get("end_time"), "结束时间")
        # 起始晚于结束属于参数错误（4002），与日志查询保持同一口径
        if start_time and end_time and start_time > end_time:
            raise TimeRangeError("起始时间不能晚于结束时间")
        return cls(batch_no, start_time, end_time)


class ReportPdfDTO(BaseDTO):
    """质检报告 PDF 导出：批次编号必填，时间范围可选用于裁剪质检单。

    质检报告针对单个批次出具，故 batch_no 必填（缺失 → 1001）；起止时间沿用
    ReportQueryDTO 的归一化与先后校验口径，不重复实现时间解析。
    """

    def __init__(self, batch_no, start_time, end_time):
        self.batch_no = batch_no
        self.start_time = start_time
        self.end_time = end_time

    @classmethod
    def parse(cls, data):
        batch_no = require_length(data.get("batch_no"), "批次编号", max_len=64)
        base = ReportQueryDTO.parse(
            {
                "batch_no": batch_no,
                "start_time": data.get("start_time"),
                "end_time": data.get("end_time"),
            }
        )
        return cls(base.batch_no, base.start_time, base.end_time)
