"""档案路由：只声明准入角色、接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from service import archive_service, auth_service

archive_bp = Blueprint("archive", __name__, url_prefix="/api")


def _current_admin():
    """从 token 解析当前管理员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )
    return payload["username"]


# ---------------- 冷库档案 ----------------


@archive_bp.get("/cold-storages")
def list_cold_storages():
    """冷库档案列表；档案维护仅管理员，查询同样要求管理员身份。"""
    _current_admin()
    page, page_size = parse_paging(request.args)
    items = archive_service.list_cold_storages(request.args, page, page_size)
    return page_result(
        items,
        archive_service.list_cold_storages_total(request.args),
        page,
        page_size,
    )


@archive_bp.post("/cold-storages")
def create_cold_storage():
    """新增冷库档案，阈值校验在 service 层。"""
    data = request.get_json() or {}
    return success(archive_service.create_cold_storage(data, _current_admin()))


@archive_bp.put("/cold-storages/<int:archive_id>")
def update_cold_storage(archive_id):
    """修改冷库档案。"""
    data = request.get_json() or {}
    return success(
        archive_service.update_cold_storage(archive_id, data, _current_admin())
    )


# ---------------- 冷链车辆档案 ----------------


@archive_bp.get("/vehicles")
def list_vehicles():
    """冷链车辆档案列表；同样仅管理员可查看。"""
    _current_admin()
    page, page_size = parse_paging(request.args)
    items = archive_service.list_vehicles(request.args, page, page_size)
    return page_result(
        items, archive_service.list_vehicles_total(request.args), page, page_size
    )


@archive_bp.post("/vehicles")
def create_vehicle():
    """新增冷链车辆档案，阈值校验在 service 层。"""
    data = request.get_json() or {}
    return success(archive_service.create_vehicle(data, _current_admin()))


@archive_bp.put("/vehicles/<int:vehicle_id>")
def update_vehicle(vehicle_id):
    """修改冷链车辆档案。"""
    data = request.get_json() or {}
    return success(archive_service.update_vehicle(vehicle_id, data, _current_admin()))
