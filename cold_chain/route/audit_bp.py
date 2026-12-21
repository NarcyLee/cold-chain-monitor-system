"""操作日志审计分析路由：概览、分组统计、异常行为检测，仅系统管理员可访问。

权限口径：与原有日志检索接口（GET /api/logs）一致——操作日志仅管理员可查，
审计分析建立在日志之上，同样限定管理员，越权由公共权限层拦截并留日志。
本蓝图为新增接口，不改动原有日志接口与 t_operation_log 表结构。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN
from common.jwt_util import extract_token
from common.resp import success
from dto.audit_dto import AuditQueryDTO
from service import audit_service, auth_service

audit_bp = Blueprint("audit", __name__, url_prefix="/api")


def _current_admin():
    """审计分析仅系统管理员可访问。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )


def _parse_query():
    """解析统一查询参数，返回 (start_time, end_time, dimension)。"""
    dto = AuditQueryDTO.from_dict(request.args)
    return dto.start_time, dto.end_time, dto.dimension


@audit_bp.get("/audit/overview")
def overview():
    """审计概览：日志总数、操作人数、登录失败、越权访问、敏感操作、导出次数。"""
    _current_admin()
    start_time, end_time, _ = _parse_query()
    return success(audit_service.overview(start_time, end_time))


@audit_bp.get("/audit/group")
def group_stat():
    """分组统计：按 dimension 返回操作类型/操作人/小时/日分布。"""
    _current_admin()
    start_time, end_time, dimension = _parse_query()
    return success(audit_service.group(start_time, end_time, dimension))


@audit_bp.get("/audit/anomalies")
def anomalies():
    """异常行为检测：高频登录失败、越权访问、敏感权限操作、非工作时段操作。"""
    _current_admin()
    start_time, end_time, _ = _parse_query()
    return success(audit_service.anomalies(start_time, end_time))
