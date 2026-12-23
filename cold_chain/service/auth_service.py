"""认证与权限服务：登录校验、JWT 签发、角色权限拦截。"""

from werkzeug.security import check_password_hash, generate_password_hash

from common.constants import ROLE_ADMIN, ROLE_ENTERPRISE_ADMIN, STATUS_USER_ENABLED
from common.exception import (
    AccountDisabledError,
    AccountOrPasswordError,
    ForbiddenError,
    UnauthorizedError,
)
from common.jwt_util import generate_token, revoke_token
from common.jwt_util import verify_token as _verify_token
from common.tenant import reset_current_enterprise_id, set_current_enterprise_id
from dto.auth_dto import LoginDTO
from model import user_model
from service.log_service import write_log


def hash_password(password):
    """生成带盐密码哈希，供初始化脚本与账号管理使用。"""
    return generate_password_hash(password)


def verify_password(password, password_hash):
    """校验密码与带盐哈希是否匹配。"""
    return check_password_hash(password_hash, password)


def login(username, password, ip):
    """登录校验：账号不存在与密码错误统一返回 2001，避免账号枚举。"""
    reset_current_enterprise_id()
    # 入参校验前置到 DTO：账号格式非法、密码为空统一抛 1001
    dto = LoginDTO.from_dict({"username": username, "password": password})

    user = user_model.get_user_by_username(dto.username)
    if not user or not verify_password(dto.password, user["password_hash"]):
        write_log(dto.username, "login_failed", "账号或密码错误", ip)
        raise AccountOrPasswordError()
    if user.get("status") != STATUS_USER_ENABLED:
        write_log(dto.username, "login_failed", "账号已禁用", ip)
        raise AccountDisabledError()

    token = generate_token(user)
    write_log(dto.username, "login", "账号登录", ip)
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    return {"token": token, "user": safe_user}


def logout(token):
    """退出登录，使 token 失效。"""
    return revoke_token(token)


def verify_token(token):
    """校验 token，失效返回 None。"""
    return _verify_token(token)


def check_permission(token, allow_roles):
    """角色权限校验：未登录抛 1002，角色不在准入集合抛 1003 并写越权日志。

    allow_roles 支持单个角色字符串或角色字符串列表，内部统一转为列表。
    管理员不自动放行：批次流转、质检提交等接口管理员只读，是否允许
    由各接口显式声明的 allow_roles 决定，避免越权。
    """
    # 每次权限校验先清空租户上下文，防止上一请求的上下文串扰
    reset_current_enterprise_id()
    payload = _verify_token(token)
    if not payload:
        raise UnauthorizedError()

    # 查库确认账号仍启用，禁用账号持旧 token 访问按 1002 处理
    user = user_model.get_user_by_id(payload.get("user_id"))
    if not user or user.get("status") != STATUS_USER_ENABLED:
        raise UnauthorizedError()

    if isinstance(allow_roles, str):
        allow_roles = [allow_roles]
    role = payload.get("role")
    # 企业超级管理员在本企业范围内拥有管理员级业务权限（租户过滤由上下文自动生效）
    role_allowed = role in allow_roles or (
        role == ROLE_ENTERPRISE_ADMIN and ROLE_ADMIN in allow_roles
    )
    if not role_allowed:
        write_log(
            payload.get("username"), "forbidden_access", ",".join(allow_roles), ""
        )
        raise ForbiddenError()
    # 认证通过后设置当前租户上下文：企业用户按企业过滤，老账号为空保持全量兼容
    set_current_enterprise_id(user.get("enterprise_id"))
    return payload
