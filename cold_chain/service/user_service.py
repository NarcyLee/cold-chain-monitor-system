"""账号服务：账号增改、启停、重置密码与越权规则校验。

业务规则：禁止修改自身角色（2005）；账号重复（2004）；账号不存在（2003）；
角色取值非法（2006）由 DTO 与 error_spec 映射统一处理。
"""

from common.constants import ROLE_ADMIN, ROLE_ENTERPRISE_ADMIN, ROLE_ENTERPRISE_OWNER
from common.exception import (
    AccountExistsError,
    AccountNotFoundError,
    ForbiddenError,
    RoleChangeForbiddenError,
)
from common.tenant import get_current_role
from dto.account_dto import AccountCreateDTO, AccountUpdateDTO, PasswordResetDTO
from model import user_model
from service.auth_service import hash_password
from service.log_service import write_log


def _plain(value):
    """枚举成员转原始取值，普通值原样返回，保证入库为字符串/数字。"""
    return getattr(value, "value", value)


def _guard_tenant_admin_role(target_role):
    """企业管理员/企业负责人不得通过账号管理新增或设置平台管理员角色。"""
    if (
        get_current_role()
        in (
            ROLE_ENTERPRISE_ADMIN,
            ROLE_ENTERPRISE_OWNER,
        )
        and target_role == ROLE_ADMIN
    ):
        raise ForbiddenError("企业内角色无权创建或设置平台管理员账号")


def _safe_user(row):
    """对外返回账号对象，剔除密码哈希。"""
    if not row:
        return None
    return {key: value for key, value in row.items() if key != "password_hash"}


def list_users(filters, page, page_size):
    """分页查询账号列表，不返回密码哈希。"""
    return user_model.list_users(filters, page, page_size)


def list_users_total(filters):
    """账号总数，供分页控件使用。"""
    return user_model.list_users_total(filters)


def create_user(data, operator):
    """新增账号并分配角色，密码经带盐哈希后入库。"""
    dto = AccountCreateDTO.from_dict(data)
    _guard_tenant_admin_role(_plain(dto.role))
    if user_model.get_user_by_username(dto.username):
        raise AccountExistsError()

    user_model.insert_user(
        {
            "username": dto.username,
            "password_hash": hash_password(dto.password),
            "role": _plain(dto.role),
            "status": 1,
        }
    )
    write_log(operator, "create_account", dto.username, "")
    return _safe_user(user_model.get_user_by_username(dto.username))


def update_user(user_id, data, operator):
    """修改账号状态或角色；目标为操作者自身且含角色字段时拒绝（2005）。"""
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise AccountNotFoundError()
    dto = AccountUpdateDTO.from_dict(data)
    if "role" in dto.fields:
        _guard_tenant_admin_role(_plain(dto.fields["role"]))
    # 企业负责人账号不可被降级或禁用（企业内唯一最高权限角色）
    if target.get("role") == ROLE_ENTERPRISE_OWNER and (
        "role" in dto.fields or dto.fields.get("status") == 0
    ):
        raise ForbiddenError("企业负责人账号不可被降级或禁用")
    if "role" in dto.fields and target["username"] == operator:
        raise RoleChangeForbiddenError()

    fields = {key: _plain(value) for key, value in dto.fields.items()}
    user_model.update_user(user_id, fields)
    write_log(operator, "update_account", "id=" + str(user_id), "")
    return _safe_user(user_model.get_user_by_id(user_id))


def reset_password(user_id, data, operator):
    """重置指定账号密码，经带盐哈希后写入。"""
    dto = PasswordResetDTO.from_dict(data)
    target = user_model.get_user_by_id(user_id)
    if not target:
        raise AccountNotFoundError()

    user_model.update_user(user_id, {"password_hash": hash_password(dto.new_password)})
    write_log(operator, "reset_password", "id=" + str(user_id), "")
    return {"id": user_id, "username": target["username"]}
