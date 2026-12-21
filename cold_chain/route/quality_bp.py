"""质检路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, quality_service

quality_bp = Blueprint("quality", __name__, url_prefix="/api")


def _current_inspector():
    """从 token 解析当前质检员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_INSPECTOR]
    )
    return payload["username"]


def _quality_reader():
    """质检查询：质检员与管理员可读，仓库操作员不可访问。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_INSPECTOR, ROLE_ADMIN],
    )


@quality_bp.post("/quality-checks")
def submit_quality():
    """提交质检结果，备注强制规则由 service 校验；仅质检员可提交。"""
    data = request.get_json() or {}
    return success(quality_service.submit_quality_check(data, _current_inspector()))


@quality_bp.get("/quality-checks")
def list_quality():
    """质检单查询；质检员与管理员只读，操作员越权返回 1003。"""
    _quality_reader()
    page, page_size = parse_paging(request.args)
    items = quality_service.list_quality_checks(request.args, page, page_size)
    return page_result(
        items,
        quality_service.list_quality_checks_total(request.args),
        page,
        page_size,
    )
