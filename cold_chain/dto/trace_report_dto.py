"""全链路溯源报告 PDF 导出 DTO。

与 ReportPdfDTO（质检报告）区分：本 DTO 服务于接口 69 溯源报告，
batch_no 必填，时间范围可选（用于裁剪温湿度/告警明细），复用 ReportQueryDTO
的归一化与先后校验口径，不重复实现时间解析。
"""

from common.validators import require_length
from dto.base import BaseDTO
from dto.report_dto import ReportQueryDTO


class TraceReportDTO(BaseDTO):
    """溯源报告导出参数：批次编号必填，起止时间可选。"""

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
