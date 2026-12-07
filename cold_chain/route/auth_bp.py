"""认证与账号路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.jwt_util import extract_token
from common.resp import success
from service import auth_service

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/login")
def login():
    """账号密码登录。"""
    data = request.get_json() or {}
    return success(auth_service.login(data.get("username"), data.get("password"),
                                      request.remote_addr))


@auth_bp.post("/logout")
def logout():
    """退出登录。"""
    token = extract_token(request.headers.get("Authorization"))
    return success(auth_service.logout(token))
