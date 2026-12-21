"""系统参数配置路由：查询全员只读，维护仅系统管理员。

仅提供配置项的展示与维护，不接入现有业务判定逻辑；本蓝图为新增接口，
不改动现有 59 接口与 config.ini 的读取路径。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from dto.config_dto import ConfigQueryDTO
from service import auth_service, config_service

config_bp = Blueprint("config", __name__, url_prefix="/api")


def _any_role():
    """参数查询对所有已登录角色只读开放。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


def _current_admin():
    """参数维护仅系统管理员。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )["username"]


@config_bp.get("/system-configs")
def list_configs():
    """接口 64：分页查询系统参数，全角色只读。"""
    _any_role()
    dto = ConfigQueryDTO.from_dict(request.args)
    page, page_size = parse_paging(request.args)
    return page_result(
        config_service.list_configs(dto.to_filters(), page, page_size),
        config_service.list_configs_total(dto.to_filters()),
        page,
        page_size,
    )


@config_bp.post("/system-configs")
def create_config():
    """接口 65：新增系统参数，仅管理员。"""
    admin = _current_admin()
    return success(config_service.create_config(request.get_json() or {}, admin))


@config_bp.put("/system-configs/<int:config_id>")
def update_config(config_id):
    """接口 66：修改系统参数，仅管理员。"""
    _current_admin()
    return success(config_service.update_config(config_id, request.get_json() or {}))
