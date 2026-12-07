"""操作日志路由：只读检索。"""

from flask import Blueprint, request

from common.resp import page_result
from service import log_service

log_bp = Blueprint("log", __name__, url_prefix="/api")


@log_bp.get("/logs")
def query_logs():
    """按条件检索日志。"""
    args = request.args
    page = args.get("page", 1, type=int)
    page_size = args.get("page_size", 20, type=int)
    items = log_service.query_logs(args, page, page_size)
    return page_result(items, len(items), page, page_size)
