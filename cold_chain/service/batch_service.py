"""批次生命周期服务：新建、入库、出库与状态流转校验。"""

from common.enums import BatchStatus, TransferType
from common.exception import (
    BatchExistsError,
    BatchNotFoundError,
    BatchStatusError,
    ThresholdTemplateNotFoundError,
    VehicleBindingError,
)
from dto.batch_dto import (
    BatchCreateDTO,
    BatchInboundDTO,
    BatchLookupDTO,
    BatchOutboundDTO,
)
from dto.threshold_dto import BatchThresholdDTO
from model import archive_model, batch_model, threshold_template_model
from service import threshold_service
from service.log_service import write_log

# 合法流转：新建 -> 在库 -> 转运中，不允许跳跃或回退
_ALLOWED_TRANSITIONS = {
    BatchStatus.NEW.value: [BatchStatus.IN_STORAGE.value],
    BatchStatus.IN_STORAGE.value: [BatchStatus.IN_TRANSIT.value],
    BatchStatus.IN_TRANSIT.value: [],
}


def validate_transfer(current_status, target_status):
    """状态顺序校验，不符抛 3006。

    ``target_status`` 允许传枚举成员（str 混入），与内部字符串集合按值比较即可。
    """
    if target_status not in _ALLOWED_TRANSITIONS.get(current_status, []):
        raise BatchStatusError()
    return True


def create_batch(data, operator):
    """新建唯一编号批次，初始状态 new；编号重复抛 3004。

    可携带品类与阈值覆盖信息：threshold_id 指定时须存在（否则 3012），
    覆盖字段由 threshold_service 解析校验；最终阈值按三级优先级生效。
    """
    dto = BatchCreateDTO.from_dict(data)
    if batch_model.get_batch_by_no(dto.batch_no):
        raise BatchExistsError()

    # 解析可选阈值信息（品类、模板主键、四个覆盖值）
    threshold = threshold_service.parse_batch_threshold(data)
    template_id = threshold["template_id"]
    if template_id is not None and not threshold_template_model.get_template_by_id(
        template_id
    ):
        raise ThresholdTemplateNotFoundError()

    payload = {
        "batch_no": dto.batch_no,
        "product_name": dto.product_name,
        "category": threshold["category"],
        "template_id": template_id,
        "status": BatchStatus.NEW.value,
        "created_by": operator,
    }
    for field, _label in BatchThresholdDTO.OVERRIDE_FIELDS:
        payload[field] = threshold[field]
    batch_model.insert_batch(payload)
    write_log(operator, "create_batch", dto.batch_no, "")
    return payload


def inbound(batch_id, location, operator):
    """入库登记：状态推进到 in_storage，事务写入流转记录；批次不存在抛 3005。"""
    batch = batch_model.get_batch_by_id(batch_id)
    if not batch:
        raise BatchNotFoundError()
    validate_transfer(batch["status"], BatchStatus.IN_STORAGE)

    dto = BatchInboundDTO.from_dict({"location": location})
    transfer = {
        "batch_no": batch["batch_no"],
        "operation_type": TransferType.INBOUND.value,
        "location": dto.location,
        "operator": operator,
    }
    batch_model.transfer_with_status(batch_id, BatchStatus.IN_STORAGE.value, transfer)
    write_log(operator, "inbound", batch["batch_no"], "")
    return {"batch": batch, "transfer": transfer}


def outbound(batch_id, vehicle_id, location, operator):
    """出库转运：校验车辆档案存在（否则 3007），绑定车辆并推进到 in_transit。"""
    batch = batch_model.get_batch_by_id(batch_id)
    if not batch:
        raise BatchNotFoundError()
    validate_transfer(batch["status"], BatchStatus.IN_TRANSIT)

    dto = BatchOutboundDTO.from_dict({"vehicle_id": vehicle_id, "location": location})
    if not archive_model.get_vehicle_by_id(dto.vehicle_id):
        raise VehicleBindingError()

    transfer = {
        "batch_no": batch["batch_no"],
        "operation_type": TransferType.OUTBOUND.value,
        "location": dto.location,
        "vehicle_id": dto.vehicle_id,
        "operator": operator,
    }
    batch_model.transfer_with_status(batch_id, BatchStatus.IN_TRANSIT.value, transfer)
    write_log(operator, "outbound", batch["batch_no"], "")
    return {"batch": batch, "transfer": transfer}


def get_batch_detail(batch_id):
    """批次详情与流转记录。"""
    batch = batch_model.get_batch_by_id(batch_id)
    return {"batch": batch, "transfers": batch_model.list_transfers(batch["batch_no"])}


def lookup_batch(batch_no):
    """扫码质检轻量查询：按批次编号精确查询，返回前端填充所需的精简字段。

    复用 batch_model.get_batch_by_no 的精确查询（与溯源主入口同一实现，
    不产生第二套查询逻辑），仅在本层挑选扫码场景需要的字段，避免把阈值覆盖
    等内部字段暴露给移动端。批次不存在抛 3005，口径与批次详情一致。
    """
    dto = BatchLookupDTO.from_dict({"batch_no": batch_no})
    batch = batch_model.get_batch_by_no(dto.batch_no)
    if not batch:
        raise BatchNotFoundError()
    return {
        "batch_no": batch.get("batch_no"),
        "product_name": batch.get("product_name"),
        "category": batch.get("category"),
        "status": batch.get("status"),
        "created_at": batch.get("created_at"),
    }


def list_batches(filters, page, page_size):
    """分页查询批次。"""
    return batch_model.list_batches(filters, page, page_size)


def list_batches_total(filters):
    """批次总数，供分页控件使用。"""
    return batch_model.list_batches_total(filters)


# -------------------- 生命周期看板业务 --------------------


def status_distribution():
    """批次状态分布：三态齐全（缺失补零），并给出总数。

    只做查询聚合，不改变任何状态。三态取值来自 BatchStatus 枚举（单一真源），
    与批次流转枚举保持一致；顺序固定为新建→在库→转运中，便于前端稳定渲染。
    """
    raw = batch_model.count_by_status()
    items = [
        {"status": status.value, "count": raw.get(status.value, 0)}
        for status in BatchStatus
    ]
    return {"total": sum(item["count"] for item in items), "items": items}


def batch_timeline(batch_no, start_time=None, end_time=None):
    """单批次状态时间线；批次不存在抛 3005，与详情查询口径一致。

    不校验流转顺序、不写入记录，只把既有新建与流转事件按时间聚合展示。
    """
    if not batch_model.get_batch_by_no(batch_no):
        raise BatchNotFoundError()
    return {
        "batch_no": batch_no,
        "events": batch_model.list_timeline(batch_no, start_time, end_time),
    }
