"""阈值路由：品类模板维护（仅管理员）+ 批次生效阈值查询（全角色只读）。

路由层只做准入角色声明、参数接收、调用 service 与返回 json，不承载业务规则。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, threshold_service

threshold_bp = Blueprint("threshold", __name__, url_prefix="/api")


def _current_admin():
    """模板维护仅管理员；角色校验由 auth_service 完成并写越权日志。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    return payload["username"]


def _any_role():
    """批次生效阈值查询：全部已登录角色只读。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


# ---------------- 品类阈值模板（仅管理员） ----------------


@threshold_bp.get("/threshold-templates")
def list_templates():
    """模板列表（管理员）。"""
    _current_admin()
    page, page_size = parse_paging(request.args)
    items = threshold_service.list_templates(page, page_size)
    return page_result(items, threshold_service.list_templates_total(), page, page_size)


@threshold_bp.post("/threshold-templates")
def create_template():
    """新增模板（管理员），阈值关系与品类唯一校验在 service 层。"""
    data = request.get_json() or {}
    return success(threshold_service.create_template(data, _current_admin()))


@threshold_bp.get("/threshold-templates/<int:template_id>")
def get_template(template_id):
    """模板详情（管理员）。"""
    _current_admin()
    return success(threshold_service.get_template(template_id))


@threshold_bp.put("/threshold-templates/<int:template_id>")
def update_template(template_id):
    """修改模板（管理员）。"""
    data = request.get_json() or {}
    return success(
        threshold_service.update_template(template_id, data, _current_admin())
    )


# ---------------- 批次生效阈值（全角色只读） ----------------


@threshold_bp.get("/batches/<batch_no>/thresholds")
def batch_thresholds(batch_no):
    """按【批次覆盖 → 品类模板 → 档案兜底】返回批次生效阈值及来源。"""
    _any_role()
    return success(threshold_service.describe_batch_thresholds(batch_no))
