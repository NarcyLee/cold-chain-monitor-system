"""企业多租户路由（FR-23）：企业注册、员工注册、邀请码与成员管理。

公开接口（无需登录）：POST /api/enterprise/register、POST /api/enterprise/employee-register；
企业超级管理员接口（仅 enterprise_admin）：邀请码生成/列表、企业信息、成员列表/更新/重置密码。
租户边界由 auth_service 权限校验写入租户上下文，service/model 自动限定本企业数据。
"""

from flask import Blueprint, request

from common.constants import ROLE_ENTERPRISE_ADMIN
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from common.tenant import set_current_role
from service import auth_service, enterprise_service

enterprise_bp = Blueprint("enterprise", __name__, url_prefix="/api")


def _current_enterprise_admin():
    """企业负责人/企业管理员可访问；越权由 auth_service 拦截并留日志。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ENTERPRISE_ADMIN]
    )
    # 兼容权限校验被测试替身的场景：确保服务层可读取操作人角色
    if payload.get("role"):
        set_current_role(payload.get("role"))
    return payload["username"]


@enterprise_bp.post("/enterprise/register")
def register_enterprise():
    """企业注册（公开）：企业名称唯一校验，成功自动生成企业超级管理员账号。"""
    data = request.get_json() or {}
    return success(enterprise_service.register_enterprise(data))


@enterprise_bp.post("/enterprise/employee-register")
def register_employee():
    """员工注册（公开）：账号+密码+邀请码，邀请码无效/过期/已使用返回对应错误码。"""
    data = request.get_json() or {}
    return success(enterprise_service.register_employee(data))


@enterprise_bp.get("/enterprise/info")
def enterprise_info():
    """查询当前企业超级管理员所属企业信息。"""
    _current_enterprise_admin()
    return success(enterprise_service.get_enterprise_info())


@enterprise_bp.get("/enterprise/invites")
def list_invites():
    """查询本企业已生成邀请码列表。"""
    _current_enterprise_admin()
    return success(enterprise_service.list_invites())


@enterprise_bp.post("/enterprise/invites")
def create_invite():
    """生成邀请码：选择目标角色（operator/inspector）与有效期。"""
    operator = _current_enterprise_admin()
    data = request.get_json() or {}
    return success(enterprise_service.create_invite(data, operator))


@enterprise_bp.get("/enterprise/members")
def list_members():
    """本企业成员分页列表（仅 enterprise_admin，租户自动过滤）。"""
    _current_enterprise_admin()
    page, page_size = parse_paging(request.args)
    items = enterprise_service.list_members(request.args, page, page_size)
    return page_result(
        items,
        enterprise_service.list_members_total(request.args),
        page,
        page_size,
    )


@enterprise_bp.put("/enterprise/members/<int:user_id>")
def update_member(user_id):
    """修改本企业成员启停或角色。"""
    operator = _current_enterprise_admin()
    data = request.get_json() or {}
    return success(enterprise_service.update_member(user_id, data, operator))


@enterprise_bp.post("/enterprise/members/<int:user_id>/reset-password")
def reset_member_password(user_id):
    """重置本企业成员密码。"""
    operator = _current_enterprise_admin()
    data = request.get_json() or {}
    return success(enterprise_service.reset_member_password(user_id, data, operator))
