"""认证路由：登录（带简易限流）与退出登录。"""

from flask import Blueprint, request

from common.exception import UnauthorizedError
from common.jwt_util import extract_token
from common.rate_limit import check_rate_limit
from common.resp import success
from config.config import get_rate_limit_config
from service import auth_service

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/login")
def login():
    """账号密码登录；同一来源 IP 在窗口内超限返回 1006（429）。"""
    data = request.get_json() or {}
    rate = get_rate_limit_config()
    check_rate_limit(
        "login",
        request.remote_addr,
        rate["login_max_attempts"],
        rate["login_window_seconds"],
    )
    return success(
        auth_service.login(
            data.get("username"), data.get("password"), request.remote_addr
        )
    )


@auth_bp.post("/logout")
def logout():
    """退出登录；无有效凭证时按 1002 处理，避免匿名调用日志接口。"""
    token = extract_token(request.headers.get("Authorization"))
    if not token:
        raise UnauthorizedError()
    return success(auth_service.logout(token))
