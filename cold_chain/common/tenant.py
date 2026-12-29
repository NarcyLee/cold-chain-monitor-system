"""多租户上下文：保存当前已认证用户所属企业 ID，供数据访问层自动追加租户过滤。

设计说明：
1. 使用 contextvars 保存请求级当前企业 ID，避免修改大量既有 service / model 函数签名；
2. 认证通过后由 auth_service.check_permission 设置：企业用户写入其 enterprise_id，
   历史兼容老账号（enterprise_id 为空）写入 None，保持原有全量查询范围；
3. 数据访问层通过 tenant_clause() / tenant_param() 仅在上下文非空时追加
   `enterprise_id = %s` 条件，未设置上下文时 SQL 与改造前完全一致，
   保证原有 834 条测试的 SQL/参数断言不受影响；
4. 请求入口与退出时重置，避免上下文串扰。
"""

from contextvars import ContextVar

# 当前请求所属企业 ID；None 表示不限租户（历史老账号或未认证场景）
_current_enterprise_id = ContextVar("current_enterprise_id", default=None)

# 当前请求登录用户角色；None 表示未设置（兼容直接调用 service 的单元测试）
_current_role = ContextVar("current_role", default=None)


def get_current_role():
    """返回当前请求登录用户角色；未设置时返回 None。"""
    return _current_role.get()


def set_current_role(role):
    """设置当前请求登录用户角色（认证通过后调用）。"""
    _current_role.set(role)


def reset_current_role():
    """清空当前请求角色上下文。"""
    _current_role.set(None)


def get_current_enterprise_id():
    """返回当前租户企业 ID；未设置或老账号返回 None。"""
    return _current_enterprise_id.get()


def set_current_enterprise_id(enterprise_id):
    """设置当前租户企业 ID（认证通过后调用）。"""
    _current_enterprise_id.set(enterprise_id)


def reset_current_enterprise_id():
    """清空当前租户上下文（企业 ID 与角色），请求结束或未认证场景调用。"""
    _current_enterprise_id.set(None)
    _current_role.set(None)


def tenant_clause(alias=""):
    """返回追加的租户条件片段与参数，无租户上下文时返回空片段与空列表。

    ``alias`` 用于联表查询（如 ``b`` 生成 ``b.enterprise_id = %s``）。
    """
    enterprise_id = _current_enterprise_id.get()
    if enterprise_id is None:
        return "", []
    column = "%s.enterprise_id" % alias if alias else "enterprise_id"
    return " AND %s = %%s" % column, [enterprise_id]


def tenant_clause_where(alias=""):
    """返回不带前导 AND 的租户条件（用于 WHERE 首条件），无上下文返回空。"""
    enterprise_id = _current_enterprise_id.get()
    if enterprise_id is None:
        return "", []
    column = "%s.enterprise_id" % alias if alias else "enterprise_id"
    return "%s = %%s" % column, [enterprise_id]


def append_tenant(where, params, alias=""):
    """在已有 WHERE 子句（形如 ' WHERE ...' 或 ''）后追加租户条件。"""
    clause, extra = tenant_clause(alias)
    if not clause:
        return where, list(params)
    if where:
        return where + clause, list(params) + extra
    return " WHERE " + clause[len(" AND ") :], list(params) + extra


def tenant_insert():
    """返回 (列SQL片段, 占位符SQL片段, 参数列表)，用于 INSERT 追加 enterprise_id。"""
    enterprise_id = _current_enterprise_id.get()
    if enterprise_id is None:
        return "", "", []
    return ", enterprise_id", ", %s", [enterprise_id]


def tenant_update_clause():
    """返回 UPDATE WHERE 追加片段与参数（无上下文返回空）。"""
    return tenant_clause()
