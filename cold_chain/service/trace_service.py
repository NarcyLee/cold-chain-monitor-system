"""溯源服务：以 batch_no 为主线聚合五类数据，完成仓储+转运两段全链路。

数据缺失时对应字段返回空数组，不视为错误；批次编号本身不存在抛 5004。
"""

from common.exception import TraceBatchNotFoundError
from model import (
    alert_model,
    archive_model,
    batch_model,
    equipment_model,
    quality_model,
    temp_model,
    transport_model,
)

# 溯源聚合时对每类明细取足够大的页数，避免分页截断链路展示
_TRACE_PAGE_SIZE = 1000


def trace_batch(batch_no):
    """按批次编号聚合基础信息、流转、温湿度、告警、质检五类数据。"""
    batch = batch_model.get_batch_by_no(batch_no)
    if not batch:
        raise TraceBatchNotFoundError()

    transfers = batch_model.list_transfers(batch_no) or []
    env_data = (
        temp_model.query_env_data(batch_no, None, None, 1, _TRACE_PAGE_SIZE) or []
    )
    alarms = alert_model.list_alarms({"batch_no": batch_no}, 1, _TRACE_PAGE_SIZE) or []
    quality_checks = (
        quality_model.list_quality_checks({"batch_no": batch_no}, 1, _TRACE_PAGE_SIZE)
        or []
    )

    return {
        "batch": batch,
        "transfers": transfers,
        "env_data": env_data,
        "alarms": alarms,
        "quality_checks": quality_checks,
        # 采集设备：按绑定批次反查，仅作展示增强；不改变五类核心溯源数据
        "equipment": equipment_model.list_by_batch(batch_no) or [],
    }


def pipeline(batch_no):
    """全链路流转流水线聚合：入库冷库 → 出库记录 → 分配车辆 + 运输路线 → 签收。

    独立只读函数，复用既有 model 查询，不改动 trace_batch 的五类核心返回结构，
    供溯源详情页追加的流水线区块使用；批次不存在抛 5004，缺失环节返回空值。
    """
    batch = batch_model.get_batch_by_no(batch_no)
    if not batch:
        raise TraceBatchNotFoundError()

    transfers = batch_model.list_transfers(batch_no) or []
    inbound = next((r for r in transfers if r.get("operation_type") == "inbound"), None)
    outbound = batch_model.get_latest_outbound_transfer(batch_no)
    routes = transport_model.list_routes_by_batch(batch_no) or []

    vehicle = None
    if outbound and outbound.get("vehicle_id"):
        vehicle = archive_model.get_vehicle_by_id(outbound["vehicle_id"])

    return {
        "batch_no": batch_no,
        "batch": batch,
        "inbound": inbound,
        "outbound": outbound,
        "vehicle": vehicle,
        "routes": routes,
    }
