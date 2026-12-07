"""批次、档案与溯源路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_OPERATOR
from common.jwt_util import extract_token
from common.resp import page_result, success
from service import auth_service, batch_service

batch_bp = Blueprint("batch", __name__, url_prefix="/api")


def _current_operator():
    """从 token 解析当前操作员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR])
    return payload["username"]


@batch_bp.post("/batches")
def create_batch():
    """新建批次。"""
    data = request.get_json() or {}
    return success(batch_service.create_batch(data, _current_operator()))


@batch_bp.post("/batches/<int:batch_id>/inbound")
def inbound(batch_id):
    """入库登记。"""
    data = request.get_json() or {}
    return success(batch_service.inbound(batch_id, data.get("location"), _current_operator()))


@batch_bp.post("/batches/<int:batch_id>/outbound")
def outbound(batch_id):
    """出库转运并绑定车辆。"""
    data = request.get_json() or {}
    return success(batch_service.outbound(
        batch_id, data.get("vehicle_id"), data.get("location"), _current_operator()))


@batch_bp.get("/batches")
def list_batches():
    """批次列表。"""
    args = request.args
    page = args.get("page", 1, type=int)
    page_size = args.get("page_size", 20, type=int)
    items = batch_service.list_batches(args, page, page_size)
    return page_result(items, len(items), page, page_size)


@batch_bp.get("/batches/<int:batch_id>")
def get_batch(batch_id):
    """批次详情。"""
    return success(batch_service.get_batch_detail(batch_id))


@batch_bp.get("/trace/<batch_no>")
def trace(batch_no):
    """全链路溯源查询。"""
    # TODO: 调用 trace_service.trace_batch(batch_no)，联查五类数据
    return success({"batch_no": batch_no})
