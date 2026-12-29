"""认证与权限服务：登录校验、JWT 签发、角色权限拦截。"""

from werkzeug.security import check_password_hash, generate_password_hash

from common.constants import (
    MUST_CHANGE_YES,
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    SMS_SCENE_LOGIN,
    SMS_SCENE_RESET_PASSWORD,
    STATUS_USER_ENABLED,
)
from common.exception import (
    AccountDisabledError,
    AccountExistsError,
    AccountNotFoundError,
    AccountOrPasswordError,
    ForbiddenError,
    ForceChangeNotAllowedError,
    ForceChangeRequiredError,
    PhoneNotBoundError,
    UnauthorizedError,
)
from common.jwt_util import generate_token, revoke_token
from common.jwt_util import verify_token as _verify_token
from common.tenant import (
    reset_current_enterprise_id,
    set_current_enterprise_id,
    set_current_role,
)
from dto.auth_dto import LoginDTO
from dto.sms_auth_dto import ForceChangeDTO, PasswordResetBySmsDTO, SmsLoginDTO
from model import user_model
from service import sms_service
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


def _login_success(user, log_action, log_content, ip):
    """登录成功统一签发 token、写日志并返回不含密码哈希的用户信息。"""
    token = generate_token(user)
    write_log(user["username"], log_action, log_content, ip)
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    return {"token": token, "user": safe_user}


def login_by_sms(phone, code, ip):
    """手机号 + 模拟验证码登录：账号不存在按 9206，禁用按 2002，验证码错误按 9204/9205。

    不改动密码登录能力，作为独立入口叠加；登录成功后返回 must_change 标记供前端强制跳转。
    """
    reset_current_enterprise_id()
    dto = SmsLoginDTO.from_dict({"phone": phone, "code": code})
    user = user_model.get_user_by_phone(dto.phone)
    if not user:
        raise PhoneNotBoundError()
    if user.get("status") != STATUS_USER_ENABLED:
        raise AccountDisabledError()
    sms_service.verify_code(dto.phone, dto.code, SMS_SCENE_LOGIN)
    return _login_success(user, "sms_login", "手机号验证码登录", ip)


def reset_password_by_sms(phone, code, new_password, ip):
    """忘记密码：手机号验证码校验通过后重置密码（9206/9204/9205）。"""
    reset_current_enterprise_id()
    dto = PasswordResetBySmsDTO.from_dict(
        {"phone": phone, "code": code, "new_password": new_password}
    )
    user = user_model.get_user_by_phone(dto.phone)
    if not user:
        raise PhoneNotBoundError()
    sms_service.verify_code(dto.phone, dto.code, SMS_SCENE_RESET_PASSWORD)
    user_model.update_user(
        user["id"], {"password_hash": hash_password(dto.new_password)}
    )
    write_log(user["username"], "reset_password_by_sms", "手机号验证码重置密码", ip)
    return {"id": user["id"], "username": user["username"]}


def force_change_on_first_login(user_id, data, ip):
    """企业负责人首次登录强制修改账号名称、新密码与可选昵称。

    仅在账号 must_change=1 时允许执行（否则 9208）；修改后清除标记并返回新 token，
    确保后续请求使用更新后的账号名与密码哈希。
    """
    reset_current_enterprise_id()
    user = user_model.get_user_by_id(user_id)
    if not user:
        raise AccountNotFoundError()
    if user.get("must_change") != MUST_CHANGE_YES:
        raise ForceChangeNotAllowedError()
    dto = ForceChangeDTO.from_dict(data)
    if dto.username != user["username"]:
        existing = user_model.get_user_by_username(dto.username)
        if existing and existing["id"] != user["id"]:
            raise AccountExistsError()
    fields = {
        "username": dto.username,
        "password_hash": hash_password(dto.new_password),
        "must_change": 0,
    }
    if dto.nickname:
        fields["nickname"] = dto.nickname
    user_model.update_user(user["id"], fields)
    updated = user_model.get_user_by_id(user["id"])
    write_log(updated["username"], "force_change_first_login", "首次登录修改账号与密码", ip)
    return _login_success(updated, "force_change_first_login", "重新签发登录态", ip)


def logout(token):
    """退出登录，使 token 失效。"""
    return revoke_token(token)


def verify_token(token):
    """校验 token，失效返回 None。"""
    return _verify_token(token)


def check_permission(token, allow_roles, allow_must_change=False):
    """角色权限校验：未登录抛 1002，角色不在准入集合抛 1003 并写越权日志。

    allow_roles 支持单个角色字符串或角色字符串列表，内部统一转为列表。
    管理员不自动放行：批次流转、质检提交等接口管理员只读，是否允许
    由各接口显式声明的 allow_roles 决定，避免越权。

    FR-24：must_change=1 的企业负责人首次登录时，除强制修改接口（显式传
    allow_must_change=True）外，访问任何业务接口均抛 9207，真正锁定系统入口。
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

    if user.get("must_change") == MUST_CHANGE_YES and not allow_must_change:
        raise ForceChangeRequiredError()

    if isinstance(allow_roles, str):
        allow_roles = [allow_roles]
    role = payload.get("role")
    # 企业负责人拥有本企业全部权限，可执行全部冷链业务操作；企业管理员在
    # 本企业范围内继承管理员级业务权限（租户过滤由上下文自动生效）
    role_allowed = (
        role == ROLE_ENTERPRISE_OWNER
        or role in allow_roles
        or (role == ROLE_ENTERPRISE_ADMIN and ROLE_ADMIN in allow_roles)
    )
    if not role_allowed:
        write_log(
            payload.get("username"), "forbidden_access", ",".join(allow_roles), ""
        )
        raise ForbiddenError()
    # 认证通过后设置当前租户上下文：企业用户按企业过滤，老账号为空保持全量兼容
    set_current_enterprise_id(user.get("enterprise_id"))
    set_current_role(role)
    return payload
