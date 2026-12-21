"""网关管理路由：网关状态与访问日志查询，仅系统管理员可访问。

本蓝图为新增接口（67 网关状态、68 访问日志），不改动任何现有业务接口与
蓝图路由。接口只做只读查询，不提供任何修改网关配置的入口（配置走 config.ini）。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN
from common.jwt_util import extract_token
from common.resp import success
from gateway import gateway_service
from gateway.gateway_dto import GatewayLogQueryDTO
from service import auth_service

gateway_bp = Blueprint("gateway", __name__, url_prefix="/api")


def _current_admin():
    """网关管理仅系统管理员可访问。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )


@gateway_bp.get("/gateway/status")
def status():
    """接口 67：网关当前生效配置与拦截能力概览。"""
    _current_admin()
    return success(gateway_service.gateway_status())


@gateway_bp.get("/gateway/access-logs")
def access_logs():
    """接口 68：网关访问日志分页查询（管理员只读）。"""
    _current_admin()
    dto = GatewayLogQueryDTO.from_dict(request.args)
    return success(
        gateway_service.list_access_logs(
            dto.page, dto.page_size, dto.ip, dto.status_code
        )
    )
