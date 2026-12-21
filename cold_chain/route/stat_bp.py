"""统计报表中心路由：经营概览、分组统计、新建趋势，全部角色只读。

权限口径：统计数据为脱敏聚合值（无密码、无私有配置），三角色均可查看，
与批次/溯源/看板的只读口径一致；越权由公共权限层统一拦截并留日志。
本蓝图为新增接口，不改动原有 50 个 API 路由。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.resp import success
from dto.stat_dto import StatQueryDTO
from service import auth_service, stat_service

stat_bp = Blueprint("stat", __name__, url_prefix="/api")


def _any_role():
    """统计查询对所有已登录角色只读开放。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


def _parse_query():
    """解析统一查询参数，返回 (start_time, end_time, dimension)。"""
    dto = StatQueryDTO.from_dict(request.args)
    return dto.start_time, dto.end_time, dto.dimension


@stat_bp.get("/statistics/overview")
def overview():
    """经营概览：批次总数、告警数、质检合格率、温湿度均值等核心指标。"""
    _any_role()
    start_time, end_time, _ = _parse_query()
    return success(stat_service.overview(start_time, end_time))


@stat_bp.get("/statistics/group")
def group_stat():
    """分组统计：按 dimension 返回批次状态/品类/冷库/告警类型/质检结论分布。

    dimension 缺省时返回批次状态分布（与概览互补，便于单一入口切换维度）。
    """
    _any_role()
    start_time, end_time, dimension = _parse_query()
    if dimension == "category":
        data = stat_service.by_category(start_time, end_time)
    elif dimension == "cold_storage":
        data = stat_service.by_cold_storage(start_time, end_time)
    elif dimension == "alarm_type":
        data = stat_service.alarm_distribution(start_time, end_time)
    elif dimension == "quality_result":
        data = stat_service.quality_distribution(start_time, end_time)
    elif dimension == "daily_trend":
        data = stat_service.daily_trend(start_time, end_time)
    else:
        # 缺省或 batch_status：批次三态分布（含总数与补零）
        data = stat_service.batch_status(start_time, end_time)
    return success(data)


@stat_bp.get("/statistics/trend")
def daily_trend():
    """批次新建日趋势：按日聚合，用于趋势折线图。"""
    _any_role()
    start_time, end_time, _ = _parse_query()
    return success(stat_service.daily_trend(start_time, end_time))
