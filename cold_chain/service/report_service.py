"""报表服务：按批次与时间范围汇总五类数据，在内存生成 CSV 文本与质检报告 PDF。

设计要点：
1. 不落地临时文件：CSV 用 ``io.StringIO``、PDF 用 ``io.BytesIO`` 在内存渲染，
   直接返回字节流供路由层作为响应体输出；
2. 数据来源复用既有数据访问层（批次、流转、温湿度、告警、质检），不重复实现
   查询逻辑；
3. 导出范围有上限（时间跨度、批次数、明细条数），避免一次请求拖垮服务，超限
   统一抛 3011；
4. 导出行为写入操作日志，满足"档案/数据导出可审计"的要求；
5. PDF 中文采用 reportlab 内置 CID 字体 STSong-Light（Adobe 中文袋，无需外部
   字体文件、不落地临时文件），保证脱离本机字体的代理沙箱也可复现。
"""

import csv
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
from common.exception import BatchNotFoundError, ReportRangeTooWideError
from dto.report_dto import ReportPdfDTO, ReportQueryDTO
from model import alert_model, batch_model, quality_model, temp_model
from service.log_service import write_log

# 单次导出的时间跨度上限（天），超过要求收窄条件
_MAX_SPAN_DAYS = 90

# 未指定批次时允许导出的最大批次数，避免全库导出
_MAX_BATCHES = 100

# 每个批次每类明细的最大取数条数，防止内存占用失控
_MAX_DETAIL_ROWS = 5000

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# 导出值转为中文展示，CSV 面向业务人员阅读，不直接暴露内部编码
_BATCH_STATUS_TEXT = {
    BATCH_STATUS_NEW: "新建",
    BATCH_STATUS_IN_STORAGE: "在库",
    BATCH_STATUS_IN_TRANSIT: "转运中",
}
_ALARM_TYPE_TEXT = {ALARM_TYPE_TEMP: "温度", ALARM_TYPE_HUMIDITY: "湿度"}
_ALARM_STATUS_TEXT = {ALARM_STATUS_PENDING: "未处理", ALARM_STATUS_CONFIRMED: "已确认"}
_TRANSFER_TEXT = {TRANSFER_INBOUND: "入库", TRANSFER_OUTBOUND: "出库"}
_RESULT_TEXT = {RESULT_PASS: "合格", RESULT_FAIL: "不合格"}


def _text(value, mapping):
    """按映射表转中文；空值回退为短横线，未知取值原样输出。"""
    if value is None or value == "":
        return "-"
    return mapping.get(value, str(value))


def _number_text(value):
    """浮点保留两位；空值输出短横线，避免 CSV 出现 None。"""
    if value is None or value == "":
        return "-"
    return "%.2f" % float(value)


def _parse_time(text):
    """把 DTO 归一化后的时间字符串转 datetime，供跨度计算。"""
    return datetime.datetime.strptime(text, _TIME_FORMAT)


def _check_scope(dto):
    """导出范围校验：未收窄条件或时间跨度过长抛 3011。"""
    if not dto.batch_no and not dto.start_time and not dto.end_time:
        raise ReportRangeTooWideError("未指定批次时必须指定时间范围")
    if dto.start_time and dto.end_time:
        span = _parse_time(dto.end_time) - _parse_time(dto.start_time)
        if span.days > _MAX_SPAN_DAYS:
            raise ReportRangeTooWideError("导出时间跨度不能超过 %d 天" % _MAX_SPAN_DAYS)


def _resolve_batches(dto):
    """确定导出批次集合：指定批次则校验存在性，否则按时间范围取有限批次。"""
    if dto.batch_no:
        batch = batch_model.get_batch_by_no(dto.batch_no)
        if not batch:
            raise BatchNotFoundError()
        return [batch]

    filters = {"start_time": dto.start_time, "end_time": dto.end_time}
    batches = batch_model.list_batches(filters, 1, _MAX_BATCHES + 1) or []
    if len(batches) > _MAX_BATCHES:
        raise ReportRangeTooWideError("导出批次数超过 %d 个，请缩小时间范围或指定批次" % _MAX_BATCHES)
    return batches


def _collect(batch_no, dto):
    """聚合单个批次的流转、温湿度、告警与质检数据。"""
    filters = {
        "batch_no": batch_no,
        "start_time": dto.start_time,
        "end_time": dto.end_time,
    }
    # 温湿度统计与顺序无关，直接按查询结果聚合，避免多余的数据搬移
    env_rows = (
        temp_model.query_env_data(
            batch_no, dto.start_time, dto.end_time, 1, _MAX_DETAIL_ROWS
        )
        or []
    )
    return {
        "transfers": batch_model.list_transfers(batch_no, dto.start_time, dto.end_time)
        or [],
        "env_data": env_rows,
        "alarms": alert_model.list_alarms(filters, 1, _MAX_DETAIL_ROWS) or [],
        "quality_checks": quality_model.list_quality_checks(
            filters, 1, _MAX_DETAIL_ROWS
        )
        or [],
    }


def _stats(rows, field):
    """统计某指标的样本数、最小值、最大值与平均值，保留两位小数。"""
    values = [float(row[field]) for row in rows if row.get(field) is not None]
    if not values:
        return 0, "-", "-", "-"
    return (
        len(values),
        "%.2f" % min(values),
        "%.2f" % max(values),
        "%.2f" % (sum(values) / len(values)),
    )


def _write_empty(writer):
    """明细为空时写一行说明，避免读者误以为导出失败。"""
    writer.writerow(["（无记录）"])


def _render(dto, operator, batches, details):
    """渲染多段式 CSV：报表头 + 五类数据分段，段间空行分隔。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")

    writer.writerow(["冷链两段溯源监测系统 汇总报表"])
    writer.writerow(["生成时间", datetime.datetime.now().strftime(_TIME_FORMAT)])
    writer.writerow(["导出人", operator])
    writer.writerow(
        [
            "筛选条件",
            "批次=" + (dto.batch_no or "全部（按时间范围）"),
            "起始=" + (dto.start_time or "-"),
            "结束=" + (dto.end_time or "-"),
        ]
    )
    writer.writerow(["批次数量", len(batches)])
    writer.writerow([])

    writer.writerow(["【批次基础信息】"])
    writer.writerow(["批次编号", "品名", "状态", "创建人", "创建时间"])
    for batch in batches:
        writer.writerow(
            [
                batch.get("batch_no", "-"),
                batch.get("product_name", "-"),
                _text(batch.get("status"), _BATCH_STATUS_TEXT),
                batch.get("created_by", "-"),
                batch.get("created_at", "-"),
            ]
        )
    writer.writerow([])

    writer.writerow(["【流转记录】"])
    writer.writerow(["批次编号", "操作类型", "地点", "车辆ID", "操作人", "记录时间"])
    transfer_count = 0
    for batch in batches:
        for row in details[batch["batch_no"]]["transfers"]:
            transfer_count += 1
            writer.writerow(
                [
                    row.get("batch_no", batch["batch_no"]),
                    _text(row.get("operation_type"), _TRANSFER_TEXT),
                    row.get("location") or "-",
                    row.get("vehicle_id") or "-",
                    row.get("operator") or "-",
                    row.get("created_at", "-"),
                ]
            )
    if transfer_count == 0:
        _write_empty(writer)
    writer.writerow([])

    writer.writerow(["【温湿度统计】"])
    writer.writerow(["批次编号", "指标", "样本数", "最小值", "最大值", "平均值"])
    for batch in batches:
        env_rows = details[batch["batch_no"]]["env_data"]
        for field, label in (("temperature", "温度(℃)"), ("humidity", "湿度(%RH)")):
            count, minimum, maximum, average = _stats(env_rows, field)
            writer.writerow(
                [batch["batch_no"], label, count, minimum, maximum, average]
            )
    writer.writerow([])

    writer.writerow(["【告警记录】"])
    writer.writerow(["批次编号", "指标", "触发值", "阈值", "状态", "触发时间", "确认人", "确认时间"])
    alarm_count = 0
    for batch in batches:
        for row in details[batch["batch_no"]]["alarms"]:
            alarm_count += 1
            writer.writerow(
                [
                    row.get("batch_no", batch["batch_no"]),
                    _text(row.get("alarm_type"), _ALARM_TYPE_TEXT),
                    _number_text(row.get("trigger_value")),
                    _number_text(row.get("threshold")),
                    _text(row.get("status"), _ALARM_STATUS_TEXT),
                    row.get("triggered_at", "-"),
                    row.get("confirmed_by") or "-",
                    row.get("confirmed_at") or "-",
                ]
            )
    if alarm_count == 0:
        _write_empty(writer)
    writer.writerow([])

    writer.writerow(["【质检记录】"])
    writer.writerow(["批次编号", "结论", "备注", "质检员", "提交时间"])
    quality_count = 0
    for batch in batches:
        for row in details[batch["batch_no"]]["quality_checks"]:
            quality_count += 1
            writer.writerow(
                [
                    row.get("batch_no", batch["batch_no"]),
                    _text(row.get("result"), _RESULT_TEXT),
                    row.get("remark") or "-",
                    row.get("inspector") or "-",
                    row.get("created_at", "-"),
                ]
            )
    if quality_count == 0:
        _write_empty(writer)

    # UTF-8 BOM 让 Excel 正确识别中文，避免打开后乱码
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")


def _filename():
    """导出文件名：固定 ASCII 前缀 + 时间戳，避免响应头编码问题。"""
    return (
        "cold_chain_report_"
        + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".csv"
    )


def export_summary(filters, operator, ip):
    """导出汇总报表，返回 (CSV 字节流, 文件名)；范围超限 3011，批次不存在 3005。"""
    dto = ReportQueryDTO.from_dict(filters)
    _check_scope(dto)
    batches = _resolve_batches(dto)
    details = {batch["batch_no"]: _collect(batch["batch_no"], dto) for batch in batches}
    content = _render(dto, operator, batches, details)
    write_log(
        operator,
        "export_report",
        "batch=%s;start=%s;end=%s;batches=%d"
        % (
            dto.batch_no or "-",
            dto.start_time or "-",
            dto.end_time or "-",
            len(batches),
        ),
        ip or "",
    )
    return content, _filename()


# -------------------- 质检报告 PDF（内存生成）--------------------

# reportlab 内置 Adobe 中文 CID 字体名，无需外部 .ttf，保证沙箱可复现
_CJK_FONT = "STSong-Light"
# A4 页面可用宽度（左右各留 20mm 边距）
_PDF_PAGE_WIDTH = A4[0] - 40 * mm
_PDF_TOP = A4[1] - 25 * mm
_PDF_LINE_HEIGHT = 7 * mm


def _ensure_cjk_font():
    """注册中文 CID 字体（幂等：已注册则跳过，避免重复注册报错）。"""
    if _CJK_FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(_CJK_FONT))


def _pdf_filename(batch_no):
    """PDF 文件名：ASCII 前缀 + 批次 + 时间戳，避免响应头编码问题。"""
    return (
        "quality_report_"
        + batch_no
        + "_"
        + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".pdf"
    )


def _draw_line(pdf, text, x, y, font_size=10):
    """用中文字体在指定坐标绘制一行文本。"""
    pdf.setFont(_CJK_FONT, font_size)
    pdf.drawString(x, y, text)


def _render_quality_pdf(batch, quality_checks, alarms, dto, operator):
    """用 reportlab 在 BytesIO 内存渲染质检报告，返回 PDF 字节流。

    报告含批次基础信息、质检单明细（结论/备注/质检员/时间）与告警概况，
    不落地任何临时文件；长文本按可用宽度折行，质检单较多时自动翻页。
    """
    _ensure_cjk_font()
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle("质检报告 " + batch["batch_no"])
    x = 20 * mm
    y = _PDF_TOP

    def newline(step=None):
        """下移一行；到达页底则翻页并重置纵坐标。"""
        nonlocal y
        y -= step or _PDF_LINE_HEIGHT
        if y < 25 * mm:
            pdf.showPage()
            y = _PDF_TOP

    # 标题
    _draw_line(pdf, "冷链两段溯源监测系统 质检报告", x, y, 16)
    newline(10 * mm)
    # 批次基础信息
    meta = [
        ("批次编号", batch.get("batch_no", "-")),
        ("品名", batch.get("product_name", "-")),
        ("当前状态", _text(batch.get("status"), _BATCH_STATUS_TEXT)),
        ("创建人", batch.get("created_by") or "-"),
        ("创建时间", batch.get("created_at") or "-"),
        ("生成时间", datetime.datetime.now().strftime(_TIME_FORMAT)),
        ("导出人", operator),
    ]
    for label, value in meta:
        _draw_line(pdf, "%s：%s" % (label, value), x, y, 10)
        newline()
    newline(4 * mm)

    # 告警概况：质检备注强制规则与未处理告警相关，报告中一并说明
    pending = sum(1 for row in alarms if row.get("status") == ALARM_STATUS_PENDING)
    confirmed = sum(1 for row in alarms if row.get("status") == ALARM_STATUS_CONFIRMED)
    _draw_line(pdf, "告警概况：未处理 %d 条，已确认 %d 条" % (pending, confirmed), x, y, 11)
    newline(8 * mm)

    # 质检单明细：最新一条为当前结论，按提交时间倒序展示
    _draw_line(pdf, "质检记录（共 %d 条）" % len(quality_checks), x, y, 11)
    newline()
    if not quality_checks:
        _draw_line(pdf, "（该批次暂无质检单）", x, y, 10)
        newline()
    for index, row in enumerate(quality_checks, 1):
        headline = "%d. 结论：%s ｜ 质检员：%s ｜ 提交时间：%s" % (
            index,
            _text(row.get("result"), _RESULT_TEXT),
            row.get("inspector") or "-",
            row.get("created_at") or "-",
        )
        _draw_line(pdf, headline, x, y, 10)
        newline()
        remark = "备注：%s" % (row.get("remark") or "-")
        # 按可用宽度折行，避免备注过长溢出页面
        while pdfmetrics.stringWidth(remark, _CJK_FONT, 9) > _PDF_PAGE_WIDTH:
            cut = len(remark)
            while (
                cut > 0
                and pdfmetrics.stringWidth(remark[:cut], _CJK_FONT, 9) > _PDF_PAGE_WIDTH
            ):
                cut -= 1
            _draw_line(pdf, remark[:cut], x + 5 * mm, y, 9)
            newline()
            remark = "  " + remark[cut:]
        _draw_line(pdf, remark, x + 5 * mm, y, 9)
        newline(6 * mm)

    newline(6 * mm)
    _draw_line(
        pdf,
        "说明：本报告由系统按质检记录内存生成，仅作归档查阅，不作为原始数据。",
        x,
        y,
        8,
    )
    pdf.save()
    return buffer.getvalue()


def export_quality_pdf(filters, operator, ip):
    """导出单批次质检报告 PDF，返回 (PDF 字节流, 文件名)。

    批次不存在抛 3005；时间格式或必填缺失由 ReportPdfDTO 抛 1001/4002。
    全程 BytesIO 内存渲染，不落地临时文件；导出行为写入操作日志。
    """
    dto = ReportPdfDTO.from_dict(filters)
    batch = batch_model.get_batch_by_no(dto.batch_no)
    if not batch:
        raise BatchNotFoundError()

    q_filters = {
        "batch_no": dto.batch_no,
        "start_time": dto.start_time,
        "end_time": dto.end_time,
    }
    quality_checks = (
        quality_model.list_quality_checks(q_filters, 1, _MAX_DETAIL_ROWS) or []
    )
    alarms = alert_model.list_alarms(q_filters, 1, _MAX_DETAIL_ROWS) or []
    content = _render_quality_pdf(batch, quality_checks, alarms, dto, operator)
    write_log(
        operator,
        "export_quality_pdf",
        "batch=%s;start=%s;end=%s;checks=%d"
        % (
            dto.batch_no,
            dto.start_time or "-",
            dto.end_time or "-",
            len(quality_checks),
        ),
        ip or "",
    )
    return content, _pdf_filename(dto.batch_no)
