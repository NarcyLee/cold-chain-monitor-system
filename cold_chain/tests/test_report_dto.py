"""报表查询 DTO 测试：时间格式归一、先后顺序与可选项处理。"""

import pytest

from common.exception import TimeRangeError, ValidationError
from dto.report_dto import ReportPdfDTO, ReportQueryDTO


def test_parse_normalizes_datetime_local():
    """datetime-local 的 T 分隔与分钟精度，统一补全为秒级 DATETIME。"""
    dto = ReportQueryDTO.from_dict(
        {
            "batch_no": " B001 ",
            "start_time": "2026-12-01T08:30",
            "end_time": "2026-12-02",
        }
    )
    assert dto.batch_no == "B001"
    assert dto.start_time == "2026-12-01 08:30:00"
    assert dto.end_time == "2026-12-02 00:00:00"


def test_parse_accepts_space_and_seconds():
    """空格分隔且带秒的写法应原样归一，不做时区换算。"""
    dto = ReportQueryDTO.from_dict(
        {"start_time": "2026-12-01 08:30:15", "end_time": "2026-12-01 09:00:00"}
    )
    assert dto.start_time == "2026-12-01 08:30:15"
    assert dto.end_time == "2026-12-01 09:00:00"


def test_parse_empty_conditions():
    """三个条件都为空时允许通过，由服务层判断范围是否过大。"""
    dto = ReportQueryDTO.from_dict({})
    assert dto.batch_no is None
    assert dto.start_time is None
    assert dto.end_time is None


def test_parse_invalid_time_format():
    """非法时间格式 → 4002。"""
    with pytest.raises(TimeRangeError) as exc:
        ReportQueryDTO.from_dict({"start_time": "2026/12/01"})
    assert exc.value.code == 4002


def test_parse_start_after_end():
    """起始晚于结束 → 4002。"""
    with pytest.raises(TimeRangeError) as exc:
        ReportQueryDTO.from_dict({"start_time": "2026-12-02", "end_time": "2026-12-01"})
    assert exc.value.code == 4002


def test_parse_non_dict_input():
    """非字典入参按空条件处理，不抛类型错误。"""
    dto = ReportQueryDTO.from_dict(None)
    assert dto.batch_no is None


def test_pdf_dto_requires_batch_no():
    """质检报告 PDF 导出缺批次编号 → 1001。"""
    with pytest.raises(ValidationError) as exc:
        ReportPdfDTO.from_dict({"start_time": "2026-12-01"})
    assert exc.value.code == 1001


def test_pdf_dto_normalizes_time():
    """质检报告 PDF 导出复用时间归一化口径。"""
    dto = ReportPdfDTO.from_dict(
        {"batch_no": " B001 ", "start_time": "2026-12-01T08:30"}
    )
    assert dto.batch_no == "B001"
    assert dto.start_time == "2026-12-01 08:30:00"


def test_pdf_dto_rejects_bad_range():
    """质检报告 PDF 导出起始晚于结束 → 4002。"""
    with pytest.raises(TimeRangeError) as exc:
        ReportPdfDTO.from_dict(
            {"batch_no": "B001", "start_time": "2026-12-02", "end_time": "2026-12-01"}
        )
    assert exc.value.code == 4002
