"""批次流转流水线路由：空闲车辆、出库调度、签收与溯源流水线。

仅新增接口，不改动既有 batch_bp / transport_bp / archive_bp 的任何路由与行为；
角色白名单：车辆分配与签收写操作限操作员/管理员，查询对所有已登录角色只读。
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
from common.resp import success
from service import auth_service, dispatch_service, trace_service

dispatch_bp = Blueprint("dispatch", __name__, url_prefix="/api")


def _current_operator():
    """车辆分配、签收写操作：操作员/管理员/企业负责人可操作；企业管理员仅查看。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR, ROLE_ADMIN]
    )
    # 企业管理员不执行出库分配车辆、批次签收等操作员业务动作
    if payload.get("role") == ROLE_ENTERPRISE_ADMIN:
        raise ForbiddenError("企业管理员不执行出库分配与批次签收操作")
    return payload["username"]


def _any_role():
    """流水线查询对所有已登录角色开放（只读）。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


@dispatch_bp.get("/vehicles/available")
def available_vehicles():
    """本企业空闲车辆列表，供出库调度下拉选择；全部角色只读。

    可选查询参数按温湿度区间筛选适合车辆：
    - batch_id：按批次生效温湿度区间筛选；
    - temp_lower / temp_upper、humidity_lower / humidity_upper：手动指定货物要求区间
      （优先于 batch_id，允许单侧边界）。
    匹配口径为车辆运行温湿度带 ⊆ 货物要求区间（不过冷也不过热）；不传筛选参数时
    返回全部本企业空闲车辆。
    """
    _any_role()
    filters = {
        "batch_id": request.args.get("batch_id"),
        "temp_lower": request.args.get("temp_lower"),
        "temp_upper": request.args.get("temp_upper"),
        "humidity_lower": request.args.get("humidity_lower"),
        "humidity_upper": request.args.get("humidity_upper"),
    }
    if any(v is not None and str(v).strip() for v in filters.values()):
        return success(dispatch_service.available_vehicles(filters))
    return success(dispatch_service.available_vehicles())


@dispatch_bp.post("/batches/<int:batch_id>/dispatch")
def dispatch_outbound(batch_id):
    """出库调度：分配本企业空闲车辆并绑定运输路线，操作员/管理员可操作。"""
    data = request.get_json() or {}
    return success(
        dispatch_service.dispatch_outbound(batch_id, data, _current_operator())
    )


@dispatch_bp.post("/batches/<int:batch_id>/sign")
def sign_off(batch_id):
    """签收完成：恢复车辆空闲并完成运输路线，操作员/管理员可操作。"""
    data = request.get_json() or {}
    return success(dispatch_service.sign_off(batch_id, data, _current_operator()))


@dispatch_bp.get("/trace/<batch_no>/pipeline")
def trace_pipeline(batch_no):
    """全链路流转流水线：入库冷库→出库→车辆+路线→签收；全部角色只读。"""
    _any_role()
    return success(trace_service.pipeline(batch_no))
