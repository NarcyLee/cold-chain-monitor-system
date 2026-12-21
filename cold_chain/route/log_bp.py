"""操作日志路由：仅系统管理员可检索，日志只读不可删除。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result
from service import auth_service, log_service

log_bp = Blueprint("log", __name__, url_prefix="/api")


@log_bp.get("/logs")
def query_logs():
    """按条件检索日志；越权访问由权限校验拦截并留痕。"""
    auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    page, page_size = parse_paging(request.args)
    items = log_service.query_logs(request.args, page, page_size)
    return page_result(
        items, log_service.query_logs_total(request.args), page, page_size
    )
