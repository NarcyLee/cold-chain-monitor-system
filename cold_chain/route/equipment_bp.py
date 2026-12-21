"""设备台账路由：接收参数、鉴权、调用 service、返回 json。

权限口径：档案维护（新增/修改）仅管理员；台账列表、详情、校准到期与质量统计
对全部已登录角色只读开放（与批次、溯源查询一致）；越权由公共权限层拦截并留日志。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.exception import EquipmentNotFoundError
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import auth_service, equipment_service

equipment_bp = Blueprint("equipment", __name__, url_prefix="/api")


def _current_admin():
    """仅管理员可维护设备档案；角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    return payload["username"]


def _any_role():
    """设备查询对所有已登录角色开放（只读）。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


@equipment_bp.get("/equipment")
def list_equipment():
    """设备台账分页列表；全部角色只读。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    return page_result(
        equipment_service.list_equipment(request.args, page, page_size),
        equipment_service.list_equipment_total(request.args),
        page,
        page_size,
    )


@equipment_bp.post("/equipment")
def create_equipment():
    """新增设备档案；仅管理员。"""
    data = request.get_json() or {}
    return success(equipment_service.create_equipment(data, _current_admin()))


@equipment_bp.put("/equipment/<int:equipment_id>")
def update_equipment(equipment_id):
    """修改设备档案；仅管理员。"""
    data = request.get_json() or {}
    return success(
        equipment_service.update_equipment(equipment_id, data, _current_admin())
    )


@equipment_bp.get("/equipment/<int:equipment_id>")
def get_equipment(equipment_id):
    """设备详情；全部角色只读，不存在返回 7001。"""
    _any_role()
    item = equipment_service.get_equipment(equipment_id)
    if not item:
        raise EquipmentNotFoundError()
    return success(item)


@equipment_bp.get("/equipment/calibration-due")
def calibration_due():
    """校准到期提醒；全部角色只读，days_ahead 为可选查询参数。"""
    _any_role()
    raw = request.args.get("days_ahead", "30")
    try:
        days_ahead = int(raw)
    except (TypeError, ValueError):
        days_ahead = 30
    if days_ahead < 1 or days_ahead > 365:
        days_ahead = 30
    return success(equipment_service.calibration_due(days_ahead))


@equipment_bp.get("/equipment/quality")
def collection_quality():
    """设备采集质量统计；全部角色只读，device_type 可选筛选。"""
    _any_role()
    return success(
        equipment_service.collection_quality(request.args.get("device_type"))
    )


@equipment_bp.get("/equipment/by-batch/<batch_no>")
def equipment_by_batch(batch_no):
    """按批次反查关联设备（溯源联动）；全部角色只读。"""
    _any_role()
    return success(
        {"batch_no": batch_no, "items": equipment_service.equipment_by_batch(batch_no)}
    )
