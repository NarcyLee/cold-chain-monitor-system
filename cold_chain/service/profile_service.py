"""个人中心服务（FR-23）：查看/修改本人昵称、上传头像。

安全约束：
1. 只能操作 token 对应的本人记录（user_id 由路由层从 token 解析，不接收前端指定）；
2. 头像上传沿用质检照片校验口径：类型白名单（9106）、大小上限（9107）、
   uuid 重命名、落盘目录由配置提供，静态访问走 send_from_directory 防路径穿越；
3. 头像可选：未上传时 avatar 为空，前端加载默认头像。
"""

import uuid
from pathlib import Path

from common.constants import SMS_SCENE_BIND_PHONE
from common.exception import (
    AccountNotFoundError,
    AvatarTooLargeError,
    AvatarTypeError,
    PhoneAlreadyBoundError,
)
from config.config import BASE_DIR, get_avatar_config
from dto.enterprise_dto import ProfileUpdateDTO
from dto.sms_auth_dto import PhoneBindDTO
from model import enterprise_model, user_model
from service import sms_service
from service.log_service import write_log


def _resolve_avatar_dir():
    """解析头像落盘目录绝对路径。"""
    configured = Path(get_avatar_config()["avatar_dir"])
    return configured if configured.is_absolute() else BASE_DIR / configured


def _file_ext(filename):
    if not filename or "." not in filename:
        return ""
    return filename.rsplit(".", 1)[-1].lower()


def validate_avatar_file(file_storage):
    """校验头像类型与大小，返回 (安全扩展名, 字节数)。"""
    if file_storage is None or not getattr(file_storage, "filename", None):
        raise AvatarTypeError()
    ext = _file_ext(file_storage.filename)
    if ext not in {item.lower() for item in get_avatar_config()["allowed_ext"]}:
        raise AvatarTypeError()
    max_bytes = get_avatar_config()["max_bytes"]
    try:
        file_storage.seek(0, 2)
        size = file_storage.tell()
        file_storage.seek(0)
    except (OSError, ValueError):
        raise AvatarTooLargeError()
    if size <= 0 or size > max_bytes:
        raise AvatarTooLargeError()
    return ext, size


def _avatar_url(avatar_path):
    """头像相对路径转为可访问 URL；未设置返回 None（前端用默认头像）。"""
    if not avatar_path:
        return None
    return "/" + str(avatar_path).replace("\\", "/").lstrip("/")


def get_profile(user_id):
    """查询本人资料；不存在抛 2003。

    FR-24：补充所属企业名称、企业ID、手机号与是否绑定企业标记，
    以区分无企业的历史存量账号（enterprise_id 为空）。
    """
    user = user_model.get_user_by_id(user_id)
    if not user:
        raise AccountNotFoundError()
    enterprise_id = user.get("enterprise_id")
    enterprise_name = None
    if enterprise_id is not None:
        try:
            enterprise = enterprise_model.get_enterprise_by_id(enterprise_id)
            if enterprise:
                enterprise_name = enterprise.get("name")
        except Exception:  # noqa: BLE001 - 企业名属展示增强，查询失败不阻断个人中心
            enterprise_name = None
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "enterprise_id": enterprise_id,
        "enterprise_name": enterprise_name,
        "has_enterprise": enterprise_id is not None,
        "nickname": user.get("nickname") or user["username"],
        "avatar": user.get("avatar"),
        "avatar_url": _avatar_url(user.get("avatar")),
        "phone": user.get("phone"),
        "must_change": user.get("must_change") or 0,
    }


def bind_phone(user_id, data, ip):
    """绑定手机号：手机号格式与唯一校验 → 验证码校验（bind_phone 场景）→ 更新本人手机号。"""
    user = user_model.get_user_by_id(user_id)
    if not user:
        raise AccountNotFoundError()
    dto = PhoneBindDTO.from_dict(data)
    existing = user_model.get_user_by_phone(dto.phone)
    if existing and existing["id"] != user_id:
        raise PhoneAlreadyBoundError()
    sms_service.verify_code(dto.phone, dto.code, SMS_SCENE_BIND_PHONE)
    try:
        user_model.update_user(user_id, {"phone": dto.phone})
    except Exception as exc:  # noqa: BLE001 - DB 唯一索引 uk_phone 并发兜底
        if "uk_phone" in str(exc) or "Duplicate" in str(exc):
            raise PhoneAlreadyBoundError()
        raise
    write_log(user["username"], "bind_phone", dto.phone, ip)
    return get_profile(user_id)


def update_nickname(user_id, data):
    """修改本人昵称并返回最新资料。"""
    dto = ProfileUpdateDTO.from_dict(data)
    if not user_model.get_user_by_id(user_id):
        raise AccountNotFoundError()
    user_model.update_user(user_id, {"nickname": dto.nickname})
    write_log("self", "update_profile", "nickname updated", "")
    return get_profile(user_id)


def upload_avatar(user_id, file_storage):
    """上传本人头像：校验 → uuid 落盘 → 更新 t_user.avatar → 返回最新资料。"""
    user = user_model.get_user_by_id(user_id)
    if not user:
        raise AccountNotFoundError()
    ext, _size = validate_avatar_file(file_storage)
    safe_name = uuid.uuid4().hex + "." + ext
    target_dir = _resolve_avatar_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(str(target_dir / safe_name))
    relative_path = str(Path(get_avatar_config()["avatar_dir"]) / safe_name).replace(
        "\\", "/"
    )
    user_model.update_user(user_id, {"avatar": relative_path})
    write_log(user["username"], "upload_avatar", safe_name, "")
    return get_profile(user_id)
