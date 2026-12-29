"""车辆温湿度调节申请路由：提交申请、完成调节、列表查询。

写操作白名单 [operator, admin]（企业负责人全权限放行、企业管理员仅查看、质检员只读），
与出库调度一致；查询对所有已登录角色只读。严格多租户隔离。
"""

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
from service import auth_service, vehicle_adjustment_service

vehicle_adjustment_bp = Blueprint("vehicle_adjustment", __name__, url_prefix="/api")


def _current_operator():
    """调节申请提交/完成：操作员、管理员/企业负责人可操作；企业管理员仅查看。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR, ROLE_ADMIN]
    )
    if payload.get("role") == ROLE_ENTERPRISE_ADMIN:
        raise ForbiddenError("企业管理员不执行车辆温湿度调节申请操作")
    return payload["username"]


def _any_role():
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


@vehicle_adjustment_bp.get("/vehicle-adjustments")
def list_adjustments():
    """分页查询本企业车辆温湿度调节申请单；全部已登录角色只读。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    rows = vehicle_adjustment_service.list_adjustments(request.args, page, page_size)
    return page_result(
        rows,
        vehicle_adjustment_service.list_adjustments_total(request.args),
        page,
        page_size,
    )


@vehicle_adjustment_bp.post("/vehicle-adjustments")
def request_adjustment():
    """提交车辆温湿度调节申请（调节中，车辆暂不可出库绑定）。"""
    data = request.get_json() or {}
    return success(
        vehicle_adjustment_service.request_adjustment(data, _current_operator())
    )


@vehicle_adjustment_bp.post("/vehicle-adjustments/<int:adjustment_id>/complete")
def complete_adjustment(adjustment_id):
    """完成车辆温湿度调节：更新车辆阈值并恢复车辆可用。"""
    return success(
        vehicle_adjustment_service.complete_adjustment(
            adjustment_id, _current_operator()
        )
    )
