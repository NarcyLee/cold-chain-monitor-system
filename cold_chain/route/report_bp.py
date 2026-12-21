"""报表导出路由：管理员与仓库操作员可导出，质检员只读不可导出。"""

from flask import Blueprint, Response, request

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.jwt_util import extract_token
from service import auth_service, report_service, trace_report_service

report_bp = Blueprint("report", __name__, url_prefix="/api")


def _export_operator():
    """导出权限：仅管理员与仓库操作员，越权抛 1003 并留痕。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN, ROLE_OPERATOR]
    )
    return payload["username"]


@report_bp.get("/reports/export")
def export_summary():
    """导出汇总报表：CSV 流直接返回，不落地临时文件。"""
    operator = _export_operator()
    content, filename = report_service.export_summary(
        request.args, operator, request.remote_addr or ""
    )
    response = Response(content, mimetype="text/csv")
    response.headers["Content-Disposition"] = 'attachment; filename="%s"' % filename
    # 报表含业务数据，禁止中间层缓存
    response.headers["Cache-Control"] = "no-store"
    return response


@report_bp.get("/reports/quality/pdf")
def export_quality_pdf():
    """导出单批次质检报告 PDF（接口 43）：内存生成、不落地，权限同汇总导出。

    仅管理员与仓库操作员可导出，质检员被拦截并留越权日志（1003）。
    """
    operator = _export_operator()
    content, filename = report_service.export_quality_pdf(
        request.args, operator, request.remote_addr or ""
    )
    response = Response(content, mimetype="application/pdf")
    response.headers["Content-Disposition"] = 'attachment; filename="%s"' % filename
    response.headers["Cache-Control"] = "no-store"
    return response


@report_bp.get("/reports/trace/pdf")
def export_trace_pdf():
    """导出全链路溯源报告 PDF（接口 69）：内存生成、不落地，权限同汇总导出。

    与接口 43（单批次质检报告）独立：本报告聚合批次基础信息、流转、温湿度、
    告警、质检与关联设备的全链路数据。仅管理员与仓库操作员可导出，质检员
    越权 1003。不改动接口 43 的任何行为。
    """
    operator = _export_operator()
    content, filename = trace_report_service.export_trace_pdf(
        request.args, operator, request.remote_addr or ""
    )
    response = Response(content, mimetype="application/pdf")
    response.headers["Content-Disposition"] = 'attachment; filename="%s"' % filename
    response.headers["Cache-Control"] = "no-store"
    return response
