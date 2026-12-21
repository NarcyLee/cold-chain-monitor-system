"""数据字典路由：查询全员只读，维护（增/改/删）仅系统管理员。

字典仅用于术语展示，不改变业务枚举判定；本蓝图为新增接口，不改动现有 59 接口。
"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from dto.dict_dto import DictQueryDTO
from service import auth_service, dict_service

dict_bp = Blueprint("dict", __name__, url_prefix="/api")


def _any_role():
    """字典查询对所有已登录角色只读开放。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


def _current_admin():
    """字典维护仅系统管理员。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_ADMIN]
    )["username"]


@dict_bp.get("/data-dicts")
def list_dicts():
    """接口 60：分页查询字典条目，全角色只读。"""
    _any_role()
    dto = DictQueryDTO.from_dict(request.args)
    page, page_size = parse_paging(request.args)
    return page_result(
        dict_service.list_dicts(dto.to_filters(), page, page_size),
        dict_service.list_dicts_total(dto.to_filters()),
        page,
        page_size,
    )


@dict_bp.post("/data-dicts")
def create_dict():
    """接口 61：新增字典条目，仅管理员。"""
    admin = _current_admin()
    return success(dict_service.create_dict(request.get_json() or {}, admin))


@dict_bp.put("/data-dicts/<int:dict_id>")
def update_dict(dict_id):
    """接口 62：修改字典条目，仅管理员。"""
    _current_admin()
    return success(dict_service.update_dict(dict_id, request.get_json() or {}))


@dict_bp.delete("/data-dicts/<int:dict_id>")
def delete_dict(dict_id):
    """接口 63：删除字典条目，仅管理员。"""
    _current_admin()
    return success(dict_service.delete_dict(dict_id))
