"""全链路溯源报告 PDF 服务（接口 69）。

与 report_service.export_quality_pdf（接口 43，单批次质检报告）定位不同：
本服务把 trace_service.trace_batch 聚合的五类数据（批次/流转/温湿度/告警/质检）
连同关联设备渲染为一份"批次追溯报告"，用于归档查阅与合规举证。

设计要点：
1. 不落地临时文件：reportlab 在 io.BytesIO 内存渲染，直接返回字节流；
2. 数据聚合复用 trace_service.trace_batch（单一真源，不重复实现查询逻辑）；
3. 中文采用 reportlab 内置 CID 字体 STSong-Light，免外部字体文件；
4. 每类明细有取数上限，超长文本按可用宽度折行，明细较多时自动翻页；
5. 批次不存在抛 5004（与溯源口径一致），导出行为写操作日志。
"""

import datetime
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from common.constants import (
    ALARM_STATUS_CONFIRMED,
    ALARM_STATUS_PENDING,
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
    RESULT_FAIL,
    RESULT_PASS,
    TRANSFER_INBOUND,
    TRANSFER_OUTBOUND,
)
from dto.trace_report_dto import TraceReportDTO
from service import trace_service
from service.log_service import write_log

# 中文字体与页面布局：与质检报告保持一致的排版口径
_CJK_FONT = "STSong-Light"
_PAGE_WIDTH = A4[0] - 40 * mm
_TOP = A4[1] - 25 * mm
_LINE_HEIGHT = 7 * mm
_MARGIN_X = 20 * mm
_BOTTOM = 25 * mm

# 每类明细渲染上限，避免超大批次内存与渲染耗时失控
_MAX_ROWS_PER_SECTION = 200

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

_BATCH_STATUS_TEXT = {
    BATCH_STATUS_NEW: "新建",
    BATCH_STATUS_IN_STORAGE: "在库",
    BATCH_STATUS_IN_TRANSIT: "转运中",
}
_ALARM_TYPE_TEXT = {ALARM_TYPE_TEMP: "温度", ALARM_TYPE_HUMIDITY: "湿度"}
_ALARM_STATUS_TEXT = {ALARM_STATUS_PENDING: "未处理", ALARM_STATUS_CONFIRMED: "已确认"}
_TRANSFER_TEXT = {TRANSFER_INBOUND: "入库", TRANSFER_OUTBOUND: "出库"}
_RESULT_TEXT = {RESULT_PASS: "合格", RESULT_FAIL: "不合格"}


def _ensure_cjk_font():
    """注册中文 CID 字体（幂等：已注册则跳过，避免重复注册报错）。"""
    if _CJK_FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(_CJK_FONT))


def _pdf_filename(batch_no):
    """PDF 文件名：ASCII 前缀 + 批次 + 时间戳，避免响应头编码问题。"""
    return (
        "trace_report_"
        + batch_no
        + "_"
        + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".pdf"
    )


def _text(value, mapping):
    """枚举值转中文展示，未知值原样返回。"""
    return mapping.get(value, value or "-")


class _PdfWriter:
    """封装 reportlab canvas：统一中文字体绘制、自动折行与翻页。"""

    def __init__(self, title):
        self.buffer = io.BytesIO()
        self.pdf = canvas.Canvas(self.buffer, pagesize=A4)
        self.pdf.setTitle(title)
        self.y = _TOP

    def line(self, text, size=10, indent=0, step=None):
        """绘制一行；超宽文本按字符折行，到达页底自动翻页。"""
        self.pdf.setFont(_CJK_FONT, size)
        x = _MARGIN_X + indent
        for segment in self._wrap(str(text), size, _PAGE_WIDTH - indent):
            if self.y < _BOTTOM:
                self.page_break()
            self.pdf.drawString(x, self.y, segment)
            self.y -= step or _LINE_HEIGHT
        if self.y < _BOTTOM:
            self.page_break()

    def section(self, title, count=None):
        """章节标题：空一行后绘制，带条目数量。"""
        self.y -= 4 * mm
        label = title + ("（共 %d 条）" % count if count is not None else "")
        self.line(label, size=11)
        self.y -= 2 * mm

    def page_break(self):
        """翻页并重置纵坐标。"""
        self.pdf.showPage()
        self.y = _TOP

    def _wrap(self, text, size, width):
        """按可用宽度把文本切成多段（含中文，逐字符测量）。"""
        if pdfmetrics.stringWidth(text, _CJK_FONT, size) <= width:
            return [text]
        segments = []
        current = ""
        for char in text:
            candidate = current + char
            if pdfmetrics.stringWidth(candidate, _CJK_FONT, size) > width and current:
                segments.append(current)
                current = char
            else:
                current = candidate
        if current:
            segments.append(current)
        return segments

    def value(self):
        """保存并返回 PDF 字节流。"""
        self.pdf.save()
        return self.buffer.getvalue()


def _render_trace_pdf(trace, operator, start_time, end_time):
    """把 trace_service 聚合的五类数据渲染为全链路 PDF 字节流。"""
    _ensure_cjk_font()
    batch = trace["batch"]
    writer = _PdfWriter("溯源报告 " + batch["batch_no"])

    writer.line("冷链两段溯源监测系统 批次追溯报告", size=16)
    writer.y -= 3 * mm

    # 批次基础信息
    writer.section("批次基础信息")
    meta = [
        ("批次编号", batch.get("batch_no", "-")),
        ("品名", batch.get("product_name", "-")),
        ("当前状态", _text(batch.get("status"), _BATCH_STATUS_TEXT)),
        ("创建人", batch.get("created_by") or "-"),
        ("创建时间", batch.get("created_at") or "-"),
        ("生成时间", datetime.datetime.now().strftime(_TIME_FORMAT)),
        ("导出人", operator),
    ]
    if start_time or end_time:
        meta.append(("查询时间范围", "%s ~ %s" % (start_time or "-", end_time or "-")))
    for label, value in meta:
        writer.line("%s：%s" % (label, value), size=10)

    # 流转记录
    transfers = trace.get("transfers") or []
    writer.section("流转记录", min(len(transfers), _MAX_ROWS_PER_SECTION))
    for index, row in enumerate(transfers[:_MAX_ROWS_PER_SECTION], 1):
        writer.line(
            "%d. %s ｜ 位置：%s ｜ 经手人：%s ｜ 时间：%s"
            % (
                index,
                _text(row.get("operation_type"), _TRANSFER_TEXT),
                row.get("location") or row.get("vehicle_id") or "-",
                row.get("operator") or "-",
                row.get("created_at") or "-",
            ),
            size=9,
        )

    # 温湿度明细
    env_rows = trace.get("env_data") or []
    writer.section("温湿度监测明细", min(len(env_rows), _MAX_ROWS_PER_SECTION))
    for index, row in enumerate(env_rows[:_MAX_ROWS_PER_SECTION], 1):
        writer.line(
            "%d. 温度：%s ℃ ｜ 湿度：%s %% ｜ 来源：%s ｜ 时间：%s"
            % (
                index,
                row.get("temperature", "-"),
                row.get("humidity", "-"),
                row.get("source") or "-",
                row.get("recorded_at") or "-",
            ),
            size=9,
        )

    # 告警记录
    alarms = trace.get("alarms") or []
    writer.section("告警记录", min(len(alarms), _MAX_ROWS_PER_SECTION))
    for index, row in enumerate(alarms[:_MAX_ROWS_PER_SECTION], 1):
        writer.line(
            "%d. 类型：%s ｜ 状态：%s ｜ 触发值：%s ｜ 阈值：%s ｜ 时间：%s"
            % (
                index,
                _text(row.get("alarm_type"), _ALARM_TYPE_TEXT),
                _text(row.get("status"), _ALARM_STATUS_TEXT),
                row.get("trigger_value", "-"),
                row.get("threshold", "-"),
                row.get("triggered_at") or "-",
            ),
            size=9,
        )

    # 质检记录
    quality_checks = trace.get("quality_checks") or []
    writer.section("质检记录", min(len(quality_checks), _MAX_ROWS_PER_SECTION))
    for index, row in enumerate(quality_checks[:_MAX_ROWS_PER_SECTION], 1):
        writer.line(
            "%d. 结论：%s ｜ 质检员：%s ｜ 时间：%s"
            % (
                index,
                _text(row.get("result"), _RESULT_TEXT),
                row.get("inspector") or "-",
                row.get("created_at") or "-",
            ),
            size=9,
        )
        if row.get("remark"):
            writer.line("备注：%s" % row["remark"], size=9, indent=5 * mm)

    # 关联设备
    equipment = trace.get("equipment") or []
    writer.section("关联采集设备", min(len(equipment), _MAX_ROWS_PER_SECTION))
    for index, row in enumerate(equipment[:_MAX_ROWS_PER_SECTION], 1):
        writer.line(
            "%d. 编号：%s ｜ 名称：%s ｜ 位置：%s"
            % (
                index,
                row.get("equipment_no") or row.get("code") or "-",
                row.get("name") or "-",
                row.get("location") or "-",
            ),
            size=9,
        )

    writer.y -= 6 * mm
    writer.line(
        "说明：本报告由系统按溯源数据内存生成，仅作归档查阅与合规举证，不作为原始数据。",
        size=8,
    )
    return writer.value()


def export_trace_pdf(filters, operator, ip):
    """导出全链路溯源报告 PDF，返回 (PDF 字节流, 文件名)。

    批次不存在抛 5004；批次编号缺失由 TraceReportDTO 抛 1001。
    全程 BytesIO 内存渲染，不落地临时文件；导出行为写入操作日志。
    """
    dto = TraceReportDTO.from_dict(filters)
    trace = trace_service.trace_batch(dto.batch_no)
    content = _render_trace_pdf(trace, operator, dto.start_time, dto.end_time)
    write_log(operator, "export_trace_pdf", "批次 " + dto.batch_no + " 溯源报告导出", ip)
    return content, _pdf_filename(dto.batch_no)
