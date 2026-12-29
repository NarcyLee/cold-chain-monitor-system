"""认证路由：登录（带简易限流）、退出登录与 FR-24 手机号验证码/首次登录强制修改。"""

from flask import Blueprint, request

from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import UnauthorizedError
from common.jwt_util import extract_token
from common.rate_limit import check_rate_limit
from common.resp import success
from config.config import get_rate_limit_config
from service import auth_service, sms_service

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


@auth_bp.post("/sms-code")
def send_sms_code():
    """发送模拟验证码（公开）：手机号 + 场景，同号码频控 9203，返回 dev_code 供课设演示。"""
    data = request.get_json() or {}
    return success(sms_service.send_code(data, request.remote_addr))


@auth_bp.post("/sms-login")
def sms_login():
    """手机号 + 验证码登录（公开）：叠加能力，不改变原账号密码登录。"""
    data = request.get_json() or {}
    return success(
        auth_service.login_by_sms(
            data.get("phone"), data.get("code"), request.remote_addr
        )
    )


@auth_bp.post("/reset-password")
def reset_password():
    """忘记密码（公开）：手机号验证码校验通过后重置密码。"""
    data = request.get_json() or {}
    return success(
        auth_service.reset_password_by_sms(
            data.get("phone"),
            data.get("code"),
            data.get("new_password"),
            request.remote_addr,
        )
    )


@auth_bp.post("/force-change")
def force_change():
    """企业负责人首次登录强制修改账号名与密码（must_change=1，否则 9208）。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [
            ROLE_ADMIN,
            ROLE_OPERATOR,
            ROLE_INSPECTOR,
            ROLE_ENTERPRISE_ADMIN,
            ROLE_ENTERPRISE_OWNER,
        ],
        allow_must_change=True,
    )
    data = request.get_json() or {}
    return success(
        auth_service.force_change_on_first_login(
            payload["user_id"], data, request.remote_addr
        )
    )
