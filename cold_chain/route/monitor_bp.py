"""温湿度、看板与告警路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.resp import page_result, success
from service import auth_service, monitor_service

monitor_bp = Blueprint("monitor", __name__, url_prefix="/api")


def _current_operator():
    """从 token 解析当前操作员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_OPERATOR, ROLE_ADMIN])
    return payload["username"]


@monitor_bp.get("/env-data")
def env_data():
    """按批次与时间段查询温湿度。"""
    args = request.args
    # TODO: 调用 env_service.query_env_data(...)
    return page_result([], 0, args.get("page", 1, type=int),
                       args.get("page_size", 20, type=int))


@monitor_bp.get("/dashboard/realtime")
def realtime():
    """实时看板数据。"""
    # TODO: 调用 env_service.get_realtime_dashboard(batch_no)
    return success({"batch_no": request.args.get("batch_no")})


@monitor_bp.get("/alarms")
def list_alarms():
    """告警列表，支持状态/批次/类型筛选。"""
    args = request.args
    page = args.get("page", 1, type=int)
    page_size = args.get("page_size", 20, type=int)
    items = monitor_service.list_alarms(args, page, page_size)
    return page_result(items, len(items), page, page_size)


@monitor_bp.post("/alarms/<int:alarm_id>/confirm")
def confirm_alarm(alarm_id):
    """确认告警，权限由 auth_service 校验。"""
    data = request.get_json() or {}
    return success(monitor_service.confirm_alarm(
        alarm_id, _current_operator(), data.get("remark", "")))
