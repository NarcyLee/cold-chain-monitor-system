"""运输路线服务：路线绑定转运批次，校验批次状态并记录操作日志。"""

from common.constants import BATCH_STATUS_IN_TRANSIT, ROUTE_STATUS_PLANNED
from common.exception import (
    BatchNotFoundError,
    BatchStatusError,
    TransportRouteNotFoundError,
)
from dto.transport_dto import RouteCreateDTO, RouteStatusDTO
from model import batch_model, transport_model
from service.log_service import write_log


def _plain(value):
    """枚举成员转原始取值，普通值原样返回。"""
    return getattr(value, "value", value)


def create_route(data, operator):
    """新增路线：批次必须存在且处于转运中，否则 3005 / 3006。"""
    dto = RouteCreateDTO.from_dict(data)
    batch = batch_model.get_batch_by_no(dto.values["batch_no"])
    if not batch:
        raise BatchNotFoundError()
    if batch["status"] != BATCH_STATUS_IN_TRANSIT:
        raise BatchStatusError("运输路线只能绑定转运中的批次")

    values = dict(dto.values, status=ROUTE_STATUS_PLANNED, created_by=operator)
    transport_model.insert_route(values)
    write_log(operator, "create_route", dto.values["batch_no"], "")
    return transport_model.get_latest_route_by_batch(dto.values["batch_no"])


def list_routes(filters, page, page_size):
    """分页查询路线。"""
    return transport_model.list_routes(filters, page, page_size)


def list_routes_total(filters):
    """路线总数。"""
    return transport_model.list_routes_total(filters)


def get_route(route_id):
    """路线详情，不存在抛 3009。"""
    route = transport_model.get_route_by_id(route_id)
    if not route:
        raise TransportRouteNotFoundError()
    return route


def update_status(route_id, data, operator):
    """更新路线状态；不存在 3009，状态非法 3010。"""
    route = transport_model.get_route_by_id(route_id)
    if not route:
        raise TransportRouteNotFoundError()
    dto = RouteStatusDTO.from_dict(data)
    transport_model.update_route_status(route_id, _plain(dto.status))
    write_log(operator, "update_route", "id=" + str(route_id), "")
    return transport_model.get_route_by_id(route_id)
