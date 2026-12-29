"""设备维保工单路由（FR-22）：接收参数、鉴权、调用 service、返回 json。

权限口径（新口径：维保申请 + 维保结果合一）：
- 操作员可新建工单提交维保申请（仅填写设备与异常描述），不能填写维保结果、不能审核/办结；
- 管理员（管理员系，企业负责人/企业管理员自动放行）可审核（办结/驳回）、填写维保内容/结果/
  下次校准时间，办结后自动回写设备校准信息；并触发校准到期提醒推送；
- 列表与详情对管理员与操作员只读开放；质检员无维保工单访问入口。
权限由公共权限层强制校验并写越权日志。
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
    """仅管理员审核维保工单并推送校准提醒。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    return payload["username"]


def _current_reporter():
    """操作员与管理员系均可提交维保申请。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR, ROLE_ADMIN]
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
    """接口 74：提交维保申请（设备 + 异常描述）；操作员与管理员系可调用。"""
    data = request.get_json() or {}
    return success(maintenance_service.create_order(data, _current_reporter()))


@maintenance_bp.put("/maintenance/orders/<int:order_id>")
def update_order(order_id):
    """接口 75：管理员审核维保工单（办结/驳回）；操作员不可调用，不存在返回 7003。"""
    data = request.get_json() or {}
    return success(maintenance_service.review_order(order_id, data, _current_admin()))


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
