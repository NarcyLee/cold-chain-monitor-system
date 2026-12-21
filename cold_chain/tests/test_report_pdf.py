"""质检报告 PDF 导出服务测试：内存生成、不落地、中文 CID 字体与错误分支。

全程 monkeypatch 数据访问层与日志写入，不连数据库、不写任何文件。
验证 PDF 字节流含 %PDF 头与内置中文字体、批次数布局及 3005 错误。
"""

import pytest

from common.exception import BatchNotFoundError
from service import report_service

_BATCH = {
    "batch_no": "B001",
    "product_name": "草莓",
    "status": "in_storage",
    "created_by": "op",
    "created_at": "2026-12-01 08:00:00",
}


@pytest.fixture(autouse=True)
def stub_models(monkeypatch):
    """替换批次/质检/告警数据访问与日志写入，隔离数据库与文件。"""
    monkeypatch.setattr(
        "model.batch_model.get_batch_by_no", lambda no: _BATCH if no == "B001" else None
    )
    monkeypatch.setattr(
        "model.quality_model.list_quality_checks",
        lambda filters, page, size: [
            {
                "result": "pass",
                "remark": "温度正常，同意放行",
                "inspector": "inspector1",
                "created_at": "2026-12-01 10:00:00",
            }
        ],
    )
    monkeypatch.setattr(
        "model.alert_model.list_alarms",
        lambda filters, page, size: [
            {"status": "pending"},
            {"status": "confirmed"},
        ],
    )
    monkeypatch.setattr(report_service, "write_log", lambda *args, **kwargs: None)


def test_export_pdf_returns_valid_bytes():
    """正常导出：返回 %PDF 字节流与 .pdf 文件名，内存生成不落地。"""
    content, filename = report_service.export_quality_pdf(
        {"batch_no": "B001"}, "admin", ""
    )
    assert content.startswith(b"%PDF-")
    assert b"%%EOF" in content
    assert filename.startswith("quality_report_B001_")
    assert filename.endswith(".pdf")


def test_export_pdf_embeds_cjk_font():
    """PDF 内嵌 STSong 中文字体，脱离本机字体也可显示中文。"""
    content, _ = report_service.export_quality_pdf({"batch_no": "B001"}, "admin", "")
    assert b"STSong" in content


def test_export_pdf_not_found():
    """批次不存在 → 3005。"""
    with pytest.raises(BatchNotFoundError) as exc:
        report_service.export_quality_pdf({"batch_no": "B404"}, "admin", "")
    assert exc.value.code == 3005


def test_export_pdf_filename_is_ascii():
    """文件名为 ASCII，避免 Content-Disposition 编码问题。"""
    _, filename = report_service.export_quality_pdf({"batch_no": "B001"}, "admin", "")
    assert filename.isascii()
