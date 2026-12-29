"""运输路线路由：操作员/管理员可创建与更新状态，全部角色可读。"""

from flask import Blueprint, request

from common.constants import (
    ROLE_ADMIN,
    ROLE_ENTERPRISE_ADMIN,
    ROLE_INSPECTOR,
    ROLE_OPERATOR,
)
from common.exception import ForbiddenError
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, transport_service

transport_bp = Blueprint("transport", __name__, url_prefix="/api")


def _current_operator():
    """操作员/管理员/企业负责人可写；企业管理员仅可查看运输路线。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR, ROLE_ADMIN]
    )
    if payload.get("role") == ROLE_ENTERPRISE_ADMIN:
        raise ForbiddenError("企业管理员仅可查看运输路线，不执行填写路线操作")
    return payload["username"]


def _any_role():
    """全部角色可读。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )
    return payload["username"]


@transport_bp.get("/routes")
def list_routes():
    """分页查询运输路线。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    items = transport_service.list_routes(request.args, page, page_size)
    return page_result(
        items, transport_service.list_routes_total(request.args), page, page_size
    )


@transport_bp.post("/routes")
def create_route():
    """新增运输路线，绑定转运中批次。"""
    data = request.get_json() or {}
    return success(transport_service.create_route(data, _current_operator()))


@transport_bp.get("/routes/<int:route_id>")
def get_route(route_id):
    """路线详情。"""
    _any_role()
    return success(transport_service.get_route(route_id))


@transport_bp.put("/routes/<int:route_id>/status")
def update_route_status(route_id):
    """更新路线状态。"""
    data = request.get_json() or {}
    return success(transport_service.update_status(route_id, data, _current_operator()))
