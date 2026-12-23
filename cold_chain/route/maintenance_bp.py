"""设备维保工单路由（FR-22）：接收参数、鉴权、调用 service、返回 json。

权限口径：管理员可增改维保工单并触发校准到期提醒推送；操作员只读查看；
质检员无维保工单访问入口（权限由公共权限层强制校验并写越权日志）。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.exception import MaintenanceOrderNotFoundError
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, maintenance_service

maintenance_bp = Blueprint("maintenance", __name__, url_prefix="/api")


def _current_admin():
    """仅管理员可维护维保工单与推送校准提醒。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    return payload["username"]


def _admin_or_operator():
    """维保工单查询对管理员与操作员只读开放。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN, ROLE_OPERATOR]
    )


@maintenance_bp.get("/maintenance/orders")
def list_orders():
    """接口 73：维保工单分页列表；管理员与操作员只读。"""
    _admin_or_operator()
    page, page_size = parse_paging(request.args)
    return page_result(
        maintenance_service.list_orders(request.args, page, page_size),
        maintenance_service.list_orders_total(request.args),
        page,
        page_size,
    )


@maintenance_bp.post("/maintenance/orders")
def create_order():
    """接口 74：新增维保工单；仅管理员。"""
    data = request.get_json() or {}
    return success(maintenance_service.create_order(data, _current_admin()))


@maintenance_bp.put("/maintenance/orders/<int:order_id>")
def update_order(order_id):
    """接口 75：修改/完成维保工单；仅管理员，工单不存在返回 7003。"""
    data = request.get_json() or {}
    return success(maintenance_service.update_order(order_id, data, _current_admin()))


@maintenance_bp.get("/maintenance/orders/<int:order_id>")
def get_order(order_id):
    """接口 76：工单详情；管理员与操作员只读，不存在返回 7003。"""
    _admin_or_operator()
    item = maintenance_service.get_order(order_id)
    if not item:
        raise MaintenanceOrderNotFoundError()
    return success(item)


@maintenance_bp.post("/maintenance/calibration-notify")
def calibration_notify():
    """接口 77：扫描校准到期设备并推送站内通知；仅管理员。"""
    operator = _current_admin()
    raw = request.args.get("days_ahead") or (request.get_json(silent=True) or {}).get(
        "days_ahead", "30"
    )
    try:
        days_ahead = int(raw)
    except (TypeError, ValueError):
        days_ahead = 30
    if days_ahead < 1 or days_ahead > 365:
        days_ahead = 30
    return success(
        maintenance_service.push_calibration_due_notifications(operator, days_ahead)
    )
