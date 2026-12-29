"""个人中心路由（FR-23）：查看/修改本人昵称、上传头像与头像静态访问。

操作对象始终是 token 对应的本人 user_id，不接受前端指定他人 ID；
头像字段名为 file，校验与安全落盘在 profile_service。
"""

from pathlib import Path

from flask import Blueprint, request, send_from_directory

from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.jwt_util import extract_token
from common.resp import success
from config.config import BASE_DIR, get_avatar_config
from service import auth_service, profile_service

profile_bp = Blueprint("profile", __name__, url_prefix="/api")

# 头像静态资源访问：非 /api 业务接口，不计入接口数；send_from_directory 防路径穿越
avatar_static_bp = Blueprint("avatar_static", __name__)

_ALL_ROLES = [
    ROLE_ADMIN,
    ROLE_OPERATOR,
    ROLE_INSPECTOR,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
]


@avatar_static_bp.get("/uploads/avatars/<path:filename>")
def uploaded_avatar(filename):
    """访问已上传的头像二进制资源。"""
    configured = Path(get_avatar_config()["avatar_dir"])
    upload_dir = configured if configured.is_absolute() else BASE_DIR / configured
    return send_from_directory(str(upload_dir), filename)


def _current_user_id():
    """任意已登录角色均可访问个人中心，返回 token 对应 user_id。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), _ALL_ROLES
    )
    return payload["user_id"]


@profile_bp.get("/profile")
def get_profile():
    """查询本人资料（昵称、头像、所属企业等）。"""
    return success(profile_service.get_profile(_current_user_id()))


@profile_bp.put("/profile")
def update_profile():
    """修改本人昵称。"""
    user_id = _current_user_id()
    data = request.get_json() or {}
    return success(profile_service.update_nickname(user_id, data))


@profile_bp.post("/profile/avatar")
def upload_avatar():
    """上传本人头像：类型白名单（9106）、大小上限（9107）、uuid 重命名落盘。"""
    user_id = _current_user_id()
    return success(profile_service.upload_avatar(user_id, request.files.get("file")))


@profile_bp.post("/profile/phone")
def bind_phone():
    """绑定本人手机号：格式/唯一校验（9201/9202）+ 验证码（9204/9205）。"""
    user_id = _current_user_id()
    data = request.get_json() or {}
    return success(profile_service.bind_phone(user_id, data, request.remote_addr))
