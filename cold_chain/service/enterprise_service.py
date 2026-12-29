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

from common.constants import (
    ACCOUNT_ROLE_CODES,
    ACCOUNT_SERIAL_DIGITS,
    ACCOUNT_SERIAL_MAX,
    INVITE_TARGET_ROLES,
    MUST_CHANGE_YES,
    OWNER_INVITE_TARGET_ROLES,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_ENTERPRISE_OWNER,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
    STATUS_USER_ENABLED,
)
from common.exception import (
    AccountExistsError,
    AccountSerialExhaustedError,
    EnterpriseMemberNotFoundError,
    EnterpriseNameExistsError,
    EnterpriseNameMismatchError,
    EnterpriseNotBoundError,
    EnterpriseNotFoundError,
    ForbiddenError,
    InviteCodeExpiredError,
    InviteCodeInvalidError,
    InviteCodeUsedError,
    RoleChangeForbiddenError,
)
from common.tenant import get_current_enterprise_id, get_current_role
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
    """自动生成企业超级管理员账号：ent<企业ID>admin，冲突时追加序号。

    仅作企业注册未自定义负责人账号时的兼容兜底，不占用成员账号流水号。
    """
    base = "ent%dadmin" % enterprise_id
    candidate = base
    suffix = 1
    while user_model.get_user_by_username(candidate):
        suffix += 1
        candidate = "%s%d" % (base, suffix)
    return candidate


def _build_member_username(enterprise_id, role, serial):
    """按约定拼接成员自动账号：E<企业ID>_<角色标识>_<4位流水号>。

    例：企业 7 的首位企业管理员为 E7_ADM_0001，首位仓库操作员为 E7_OP_0001，
    首位质检员为 E7_QC_0001；ADM / OP / QC 流水号按角色各自独立从 0001 起算。
    仅含字母、数字、下划线且字母开头，符合账号格式规则。
    """
    role_code = ACCOUNT_ROLE_CODES.get(role)
    if not role_code:
        raise InviteCodeInvalidError()
    return "E%d_%s_%0*d" % (
        enterprise_id,
        role_code,
        ACCOUNT_SERIAL_DIGITS,
        serial,
    )


def _allocate_member_username(enterprise_id, role):
    """按角色分配独立流水号并生成成员账号，账号已被占用时继续取下一号。

    流水号由数据库按角色列原子递增（各角色独立从 0001 起、只增不减、不回收）；
    若生成账号与历史自定义账号偶发重名，则继续消耗该角色下一号重试（已消耗的
    号同样不回收），上限 4 位 9999。
    """
    role_code = ACCOUNT_ROLE_CODES.get(role)
    if not role_code:
        raise InviteCodeInvalidError()
    for _ in range(20):
        serial = enterprise_model.allocate_account_serial(enterprise_id, role_code)
        if serial is None:
            raise EnterpriseNotFoundError()
        if serial > ACCOUNT_SERIAL_MAX:
            raise AccountSerialExhaustedError()
        candidate = _build_member_username(enterprise_id, role, serial)
        if not user_model.get_user_by_username(candidate):
            return candidate
    raise AccountExistsError()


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
            "role": ROLE_ENTERPRISE_OWNER,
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
    """生成邀请码：选择目标角色与有效期，按当前登录人角色强制校验目标角色范围。

    企业负责人可生成企业管理员/仓库操作员/质检员邀请码；企业管理员仅可生成
    仓库操作员/质检员邀请码（后端二次强制校验，前端隐藏不作为权限依据）。
    """
    enterprise_id = _require_bound_enterprise()
    dto = InviteCreateDTO.from_dict(data)
    caller_role = get_current_role()
    if caller_role in (ROLE_OPERATOR, ROLE_INSPECTOR):
        raise ForbiddenError("当前角色无权生成邀请码")
    allowed_roles = (
        OWNER_INVITE_TARGET_ROLES
        if caller_role == ROLE_ENTERPRISE_OWNER
        else INVITE_TARGET_ROLES
    )
    if dto.target_role not in allowed_roles:
        raise ForbiddenError("当前角色无权生成该目标角色的邀请码")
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
    """员工邀请注册：校验企业与邀请码 → 自动生成账号 → 消耗邀请码 → 建账号。

    账号由后端按「E<企业ID>_<角色标识>_<4位流水号>」自动生成（ADM / OP / QC
    按角色独立从 0001 起、只增不减、永久不回收）；昵称可选且允许重复（未填默认同自动账号），不校验昵称唯一。
    邀请码一次性消耗：先校验企业名称与邀请码有效性，再分配流水号并原子消耗邀请码，
    最后创建归属企业、目标角色的账号。企业名称须与邀请码所属企业一致，防止错填或冒用。
    """
    dto = EmployeeRegisterDTO.from_dict(data)
    invite = enterprise_model.get_invite_by_code(dto.invite_code)
    if not invite:
        raise InviteCodeInvalidError()
    if invite.get("target_role") == ROLE_ENTERPRISE_OWNER:
        # 企业负责人仅能由企业注册自动生成且全企业唯一，禁止通过邀请码创建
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

    username = _allocate_member_username(invite["enterprise_id"], invite["target_role"])

    consumed = enterprise_model.consume_invite(invite["id"], username)
    if consumed == 0:
        raise InviteCodeUsedError()

    user_model.insert_user(
        {
            "username": username,
            "password_hash": hash_password(dto.password),
            "role": invite["target_role"],
            "status": STATUS_USER_ENABLED,
            "enterprise_id": invite["enterprise_id"],
            "nickname": dto.nickname or username,
        }
    )
    write_log(username, "employee_register", dto.invite_code, "")
    return _safe_user(user_model.get_user_by_username(username))


def list_members(filters, page, page_size):
    """当前企业成员列表（租户上下文自动限定本企业成员）。"""
    _require_bound_enterprise()
    return user_model.list_users(filters, page, page_size)


def list_members_total(filters):
    """当前企业成员总数。"""
    _require_bound_enterprise()
    return user_model.list_users_total(filters)


def update_member(user_id, data, operator):
    """修改本企业成员启停或角色，按操作人角色强制校验管理范围。

    规则：
    1. 禁止修改自身角色（2005）；
    2. 企业负责人账号不可被降级或禁用；
    3. 企业管理员仅可启用/禁用、操作员与质检员之间互转角色，不可修改企业
       负责人、其他企业管理员；
    4. 企业负责人可启用/禁用全部成员，但角色修改仅支持操作员/质检员互转。
    """
    _require_bound_enterprise()
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise EnterpriseMemberNotFoundError()
    dto = MemberUpdateDTO.from_dict(data)
    if "role" in dto.fields and target["username"] == operator:
        raise RoleChangeForbiddenError()

    caller_role = get_current_role() or ROLE_ENTERPRISE_ADMIN
    target_role = target.get("role")
    if target_role == ROLE_ENTERPRISE_OWNER:
        if "role" in dto.fields:
            raise ForbiddenError("企业负责人账号不可被降级")
        if dto.fields.get("status") == 0:
            raise ForbiddenError("企业负责人账号不可被禁用")
    if caller_role == ROLE_ENTERPRISE_ADMIN and target_role not in (
        ROLE_OPERATOR,
        ROLE_INSPECTOR,
    ):
        raise ForbiddenError("企业管理员仅可管理仓库操作员与质检员")
    if "role" in dto.fields and target_role not in (ROLE_OPERATOR, ROLE_INSPECTOR):
        raise ForbiddenError("仅支持仓库操作员与质检员之间进行角色互转")

    user_model.update_user(user_id, dict(dto.fields))
    write_log(operator, "update_enterprise_member", "id=%d" % user_id, "")
    return _safe_user(user_model.get_user_by_id(user_id))


def reset_member_password(user_id, data, operator):
    """重置本企业成员密码，企业管理员仅可重置操作员、质检员密码。"""
    _require_bound_enterprise()
    dto = PasswordResetDTO.from_dict(data)
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise EnterpriseMemberNotFoundError()
    caller_role = get_current_role() or ROLE_ENTERPRISE_ADMIN
    target_role = target.get("role")
    if target_role == ROLE_ENTERPRISE_OWNER:
        raise ForbiddenError("企业负责人账号密码不可通过成员管理重置")
    if caller_role == ROLE_ENTERPRISE_ADMIN and target_role not in (
        ROLE_OPERATOR,
        ROLE_INSPECTOR,
    ):
        raise ForbiddenError("企业管理员仅可管理仓库操作员与质检员")
    user_model.update_user(user_id, {"password_hash": hash_password(dto.new_password)})
    write_log(operator, "reset_enterprise_member_password", "id=%d" % user_id, "")
    return {"id": user_id, "username": target["username"]}
