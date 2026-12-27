"""企业多租户与邀请码服务（FR-23）：企业注册、邀请码生成/校验、员工注册、成员管理。

业务规则：
1. 企业名称唯一（9101）；注册成功自动创建该企业超级管理员账号并返回初始凭据；
2. 邀请码仅企业超级管理员可生成，目标角色限 operator/inspector，默认 24 小时有效、
   最长 720 小时；邀请码一次性消耗，无效/过期/已使用分别返回 9103/9104/9105；
3. 员工注册必须携带有效邀请码与企业名称，企业名称须与邀请码所属企业一致
   （不一致 9111），自动归属邀请码所属企业并分配目标角色，
   无邀请码或企业名不匹配不能注册普通员工账号；
4. 企业超级管理员仅能管理自己企业成员（成员查询/更新/重置密码按租户上下文过滤）。
"""

import datetime
import secrets

from common.constants import MUST_CHANGE_YES, ROLE_ENTERPRISE_ADMIN, STATUS_USER_ENABLED
from common.exception import (
    AccountExistsError,
    EnterpriseMemberNotFoundError,
    EnterpriseNameExistsError,
    EnterpriseNameMismatchError,
    EnterpriseNotBoundError,
    EnterpriseNotFoundError,
    InviteCodeExpiredError,
    InviteCodeInvalidError,
    InviteCodeUsedError,
    RoleChangeForbiddenError,
)
from common.tenant import get_current_enterprise_id
from dto.account_dto import PasswordResetDTO
from dto.enterprise_dto import (
    EmployeeRegisterDTO,
    EnterpriseRegisterDTO,
    InviteCreateDTO,
    MemberUpdateDTO,
)
from model import enterprise_model, user_model
from service.auth_service import hash_password
from service.log_service import write_log

# 邀请码字符集：去掉易混淆字符，8 位随机码
_INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_INVITE_LENGTH = 8
_TIME_FMT = "%Y-%m-%d %H:%M:%S"


def _safe_user(row):
    """剔除密码哈希，避免敏感字段外泄。"""
    if not row:
        return None
    return {key: value for key, value in row.items() if key != "password_hash"}


def _now_text():
    return datetime.datetime.now().strftime(_TIME_FMT)


def _generate_invite_code():
    """生成唯一邀请码，冲突时重试。"""
    for _ in range(10):
        code = "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(_INVITE_LENGTH))
        if not enterprise_model.get_invite_by_code(code):
            return code
    raise RuntimeError("邀请码生成失败，请重试")


def _generate_admin_username(enterprise_id):
    """自动生成企业超级管理员账号：ent<企业ID>admin，冲突时追加序号。"""
    base = "ent%dadmin" % enterprise_id
    candidate = base
    suffix = 1
    while user_model.get_user_by_username(candidate):
        suffix += 1
        candidate = "%s%d" % (base, suffix)
    return candidate


def register_enterprise(data):
    """企业注册：企业名称唯一校验 → 建企业 → 自动生成企业超级管理员账号。

    返回企业信息与管理员初始凭据（明文密码仅在注册响应返回一次，入库为带盐哈希）。
    """
    dto = EnterpriseRegisterDTO.from_dict(data)
    if enterprise_model.get_enterprise_by_name(dto.enterprise_name):
        raise EnterpriseNameExistsError()
    enterprise_model.insert_enterprise(
        {
            "name": dto.enterprise_name,
            "contact_person": dto.contact_person,
            "contact_phone": dto.contact_phone,
            "status": 1,
        }
    )
    enterprise = enterprise_model.get_enterprise_by_name(dto.enterprise_name)
    enterprise_id = enterprise["id"]

    if dto.admin_username:
        admin_username = dto.admin_username
        if user_model.get_user_by_username(admin_username):
            raise AccountExistsError()
    else:
        admin_username = _generate_admin_username(enterprise_id)
    admin_password = dto.admin_password or secrets.token_urlsafe(9)

    user_model.insert_user(
        {
            "username": admin_username,
            "password_hash": hash_password(admin_password),
            "role": ROLE_ENTERPRISE_ADMIN,
            "status": STATUS_USER_ENABLED,
            "enterprise_id": enterprise_id,
            "nickname": dto.contact_person,
            # FR-24：企业负责人首次登录须强制修改账号名称与新密码
            "must_change": MUST_CHANGE_YES,
        }
    )
    write_log(admin_username, "register_enterprise", dto.enterprise_name, "")
    return {
        "enterprise": enterprise,
        "admin": {"username": admin_username, "password": admin_password},
    }


def _require_bound_enterprise():
    """读取当前租户企业 ID；未绑定企业的老账号执行企业级操作抛 9108。"""
    enterprise_id = get_current_enterprise_id()
    if enterprise_id is None:
        raise EnterpriseNotBoundError()
    return enterprise_id


def create_invite(data, operator):
    """企业超级管理员生成邀请码：选择目标角色与有效期，返回邀请码记录。"""
    enterprise_id = _require_bound_enterprise()
    dto = InviteCreateDTO.from_dict(data)
    expires_at = datetime.datetime.now() + datetime.timedelta(hours=dto.expires_hours)
    record = {
        "enterprise_id": enterprise_id,
        "invite_code": _generate_invite_code(),
        "target_role": dto.target_role,
        "expires_at": expires_at.strftime(_TIME_FMT),
        "consumed": 0,
        "created_by": operator,
    }
    enterprise_model.insert_invite(record)
    write_log(
        operator,
        "create_invite",
        "%s role=%s" % (record["invite_code"], dto.target_role),
        "",
    )
    return record


def list_invites():
    """查询当前企业邀请码列表。"""
    enterprise_id = _require_bound_enterprise()
    return enterprise_model.list_invites_by_enterprise(enterprise_id)


def get_enterprise_info():
    """查询当前登录账号所属企业信息。"""
    enterprise_id = _require_bound_enterprise()
    enterprise = enterprise_model.get_enterprise_by_id(enterprise_id)
    if not enterprise:
        raise EnterpriseNotFoundError()
    return enterprise


def register_employee(data):
    """员工注册：企业名称与邀请码所属企业一致性校验（9111）+ 邀请码校验 → 建账号。

    邀请码一次性消耗：先校验企业名称与邀请码有效性、账号唯一，再原子消耗邀请码，
    最后创建账号归属企业。企业名称须与邀请码所属企业一致，防止错填或冒用。
    """
    dto = EmployeeRegisterDTO.from_dict(data)
    invite = enterprise_model.get_invite_by_code(dto.invite_code)
    if not invite:
        raise InviteCodeInvalidError()
    if invite.get("consumed"):
        raise InviteCodeUsedError()
    expires_at = invite.get("expires_at")
    if expires_at is not None and str(expires_at)[:19] < _now_text():
        raise InviteCodeExpiredError()
    enterprise = enterprise_model.get_enterprise_by_id(invite["enterprise_id"])
    if not enterprise or enterprise.get("status") != 1:
        raise EnterpriseNotFoundError()
    if str(dto.enterprise_name).strip() != str(enterprise.get("name") or "").strip():
        raise EnterpriseNameMismatchError()
    if user_model.get_user_by_username(dto.username):
        raise AccountExistsError()

    consumed = enterprise_model.consume_invite(invite["id"], dto.username)
    if consumed == 0:
        raise InviteCodeUsedError()

    user_model.insert_user(
        {
            "username": dto.username,
            "password_hash": hash_password(dto.password),
            "role": invite["target_role"],
            "status": STATUS_USER_ENABLED,
            "enterprise_id": invite["enterprise_id"],
            "nickname": dto.username,
        }
    )
    write_log(dto.username, "employee_register", dto.invite_code, "")
    return _safe_user(user_model.get_user_by_username(dto.username))


def list_members(filters, page, page_size):
    """当前企业成员列表（租户上下文自动限定本企业成员）。"""
    _require_bound_enterprise()
    return user_model.list_users(filters, page, page_size)


def list_members_total(filters):
    """当前企业成员总数。"""
    _require_bound_enterprise()
    return user_model.list_users_total(filters)


def update_member(user_id, data, operator):
    """企业超级管理员修改本企业成员启停或角色；禁止修改自身角色（2005）。"""
    _require_bound_enterprise()
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise EnterpriseMemberNotFoundError()
    dto = MemberUpdateDTO.from_dict(data)
    if "role" in dto.fields and target["username"] == operator:
        raise RoleChangeForbiddenError()
    user_model.update_user(user_id, dict(dto.fields))
    write_log(operator, "update_enterprise_member", "id=%d" % user_id, "")
    return _safe_user(user_model.get_user_by_id(user_id))


def reset_member_password(user_id, data, operator):
    """企业超级管理员重置本企业成员密码。"""
    _require_bound_enterprise()
    dto = PasswordResetDTO.from_dict(data)
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise EnterpriseMemberNotFoundError()
    user_model.update_user(user_id, {"password_hash": hash_password(dto.new_password)})
    write_log(operator, "reset_enterprise_member_password", "id=%d" % user_id, "")
    return {"id": user_id, "username": target["username"]}
