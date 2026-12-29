"""账号管理路由：仅系统管理员可访问，入参交由 DTO/服务层校验。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from common.tenant import set_current_role
from service import auth_service, user_service

account_bp = Blueprint("account", __name__, url_prefix="/api")


def _current_admin():
    """从 token 解析当前管理员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    if payload.get("role"):
        set_current_role(payload.get("role"))
    return payload["username"]


@account_bp.get("/accounts")
def list_accounts():
    """分页查询账号列表；仅管理员可查看，响应不含密码哈希。"""
    _current_admin()
    page, page_size = parse_paging(request.args)
    items = user_service.list_users(request.args, page, page_size)
    return page_result(
        items, user_service.list_users_total(request.args), page, page_size
    )


@account_bp.post("/accounts")
def create_account():
    """新增账号并分配角色。"""
    data = request.get_json() or {}
    return success(user_service.create_user(data, _current_admin()))


@account_bp.put("/accounts/<int:user_id>")
def update_account(user_id):
    """修改账号状态或角色。"""
    data = request.get_json() or {}
    return success(user_service.update_user(user_id, data, _current_admin()))


@account_bp.post("/accounts/<int:user_id>/reset-password")
def reset_password(user_id):
    """重置指定账号密码。"""
    data = request.get_json() or {}
    return success(user_service.reset_password(user_id, data, _current_admin()))
