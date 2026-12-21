"""温湿度、看板与告警路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, env_service, monitor_service

monitor_bp = Blueprint("monitor", __name__, url_prefix="/api")


def _current_operator():
    """从 token 解析当前操作员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR, ROLE_ADMIN]
    )
    return payload["username"]


def _any_role():
    """温湿度、看板与告警查询对所有已登录角色开放（只读）。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


@monitor_bp.get("/env-data")
def env_data():
    """按批次与时间段查询温湿度；全部角色只读。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    data = env_service.query_env_data(
        request.args.get("batch_no"),
        request.args.get("start_time"),
        request.args.get("end_time"),
        page,
        page_size,
    )
    return page_result(data["list"], data["total"], page, page_size)


@monitor_bp.get("/dashboard/realtime")
def realtime():
    """实时看板数据；刷新间隔与点数由前端按配置读取，全部角色只读。"""
    _any_role()
    return success(env_service.dashboard_realtime(request.args.get("batch_no")))


@monitor_bp.get("/alarms")
def list_alarms():
    """告警列表，支持状态/批次/类型筛选；全部角色只读。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    items = monitor_service.list_alarms(request.args, page, page_size)
    return page_result(
        items, monitor_service.list_alarms_total(request.args), page, page_size
    )


@monitor_bp.post("/alarms/<int:alarm_id>/confirm")
def confirm_alarm(alarm_id):
    """确认告警，权限由 auth_service 校验。"""
    data = request.get_json() or {}
    return success(
        monitor_service.confirm_alarm(
            alarm_id, _current_operator(), data.get("remark", "")
        )
    )
