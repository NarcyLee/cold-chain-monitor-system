"""批次、档案与溯源路由：只接收参数、调用 service、返回 json。"""

from flask import Blueprint, request

from common.constants import ROLE_ADMIN, ROLE_INSPECTOR, ROLE_OPERATOR
from common.jwt_util import extract_token
from common.paging import parse_paging
from common.resp import page_result, success
from dto.board_dto import BoardQueryDTO, TimelineQueryDTO
from service import auth_service, batch_service, trace_service

batch_bp = Blueprint("batch", __name__, url_prefix="/api")


def _current_operator():
    """从 token 解析当前操作员，角色校验由 auth_service 完成。"""
    payload = auth_service.check_permission(
        extract_token(request.headers.get("Authorization")), [ROLE_OPERATOR]
    )
    return payload["username"]


def _any_role():
    """批次与溯源查询对所有已登录角色开放（只读）。"""
    return auth_service.check_permission(
        extract_token(request.headers.get("Authorization")),
        [ROLE_ADMIN, ROLE_OPERATOR, ROLE_INSPECTOR],
    )


@batch_bp.post("/batches")
def create_batch():
    """新建批次。"""
    data = request.get_json() or {}
    return success(batch_service.create_batch(data, _current_operator()))


@batch_bp.post("/batches/<int:batch_id>/inbound")
def inbound(batch_id):
    """入库登记。"""
    data = request.get_json() or {}
    return success(
        batch_service.inbound(batch_id, data.get("location"), _current_operator())
    )


@batch_bp.post("/batches/<int:batch_id>/outbound")
def outbound(batch_id):
    """出库转运并绑定车辆。"""
    data = request.get_json() or {}
    return success(
        batch_service.outbound(
            batch_id, data.get("vehicle_id"), data.get("location"), _current_operator()
        )
    )


@batch_bp.get("/batches")
def list_batches():
    """批次列表；全部角色只读。"""
    _any_role()
    page, page_size = parse_paging(request.args)
    items = batch_service.list_batches(request.args, page, page_size)
    return page_result(
        items, batch_service.list_batches_total(request.args), page, page_size
    )


@batch_bp.get("/batches/<int:batch_id>")
def get_batch(batch_id):
    """批次详情；全部角色只读。"""
    _any_role()
    return success(batch_service.get_batch_detail(batch_id))


@batch_bp.get("/trace/<batch_no>")
def trace(batch_no):
    """全链路溯源查询：全部角色只读，按批次聚合五类数据。"""
    _any_role()
    return success(trace_service.trace_batch(batch_no))


@batch_bp.get("/batches/lookup/<batch_no>")
def lookup_batch(batch_no):
    """扫码质检轻量查询：按批次编号精确查询批次简要信息，全部角色只读。

    与 /batches/<int:batch_id> 不冲突：int 转换器只匹配数字主键，字符串编号
    由本路由处理；与 /batches（列表模糊查）区分，本接口为精确匹配且只返回
    扫码填充所需字段。批次不存在由 service 抛 3005。
    """
    _any_role()
    return success(batch_service.lookup_batch(batch_no))


# -------------------- 生命周期看板（全部角色只读）--------------------


@batch_bp.get("/batches/board/summary")
def board_summary():
    """状态分布统计：三态数量与总数，全部角色只读。

    路由置于 /batches/<int:batch_id> 之后无冲突：int 转换器不匹配 "board"，
    Flask 静态段优先，board 路径不会被详情路由捕获。
    """
    _any_role()
    return success(batch_service.status_distribution())


@batch_bp.get("/batches/board/list")
def board_list():
    """看板批次筛选分页：状态/品名/批次/时间范围，全部角色只读。

    复用批次列表 service/model，仅新增 DTO 入参校验，不产生第二套查询实现。
    """
    _any_role()
    dto = BoardQueryDTO.from_dict(request.args)
    page, page_size = parse_paging(request.args)
    filters = dto.to_filters()
    return page_result(
        batch_service.list_batches(filters, page, page_size),
        batch_service.list_batches_total(filters),
        page,
        page_size,
    )


@batch_bp.get("/batches/board/timeline")
def board_timeline():
    """状态时间线：按批次编号聚合新建与流转事件，全部角色只读。

    批次编号与时间范围经 TimelineQueryDTO 校验；批次不存在由 service 抛 3005。
    """
    _any_role()
    dto = TimelineQueryDTO.from_dict(request.args)
    result = batch_service.batch_timeline(dto.batch_no, dto.start_time, dto.end_time)
    return success(result)
