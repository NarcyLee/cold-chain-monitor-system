"""批次生命周期服务：新建、入库、出库与状态流转校验。"""

from common.constants import (
    BATCH_STATUS_IN_STORAGE,
    BATCH_STATUS_IN_TRANSIT,
    BATCH_STATUS_NEW,
    TRANSFER_INBOUND,
    TRANSFER_OUTBOUND,
)
from common.exception import BatchStatusError
from model import batch_model
from service.log_service import write_log

# 合法流转：新建 -> 在库 -> 转运中，不允许跳跃或回退
_ALLOWED_TRANSITIONS = {
    BATCH_STATUS_NEW: [BATCH_STATUS_IN_STORAGE],
    BATCH_STATUS_IN_STORAGE: [BATCH_STATUS_IN_TRANSIT],
    BATCH_STATUS_IN_TRANSIT: [],
}


def validate_transfer(current_status, target_status):
    """状态顺序校验，不符抛 3006。"""
    if target_status not in _ALLOWED_TRANSITIONS.get(current_status, []):
        raise BatchStatusError()
    return True


def create_batch(data, operator):
    """新建唯一编号批次，初始状态 new。"""
    # TODO: 校验编号唯一（重复抛 3004）、参数必填、角色权限
    payload = dict(data, status=BATCH_STATUS_NEW, created_by=operator)
    batch_model.insert_batch(payload)
    write_log(operator, "create_batch", data["batch_no"], "")
    return payload


def inbound(batch_id, location, operator):
    """入库登记：状态推进到 in_storage，事务写入流转记录。"""
    batch = batch_model.get_batch_by_id(batch_id)
    validate_transfer(batch["status"], BATCH_STATUS_IN_STORAGE)
    transfer = {
        "batch_no": batch["batch_no"],
        "operation_type": TRANSFER_INBOUND,
        "location": location,
        "operator": operator,
    }
    batch_model.transfer_with_status(batch_id, BATCH_STATUS_IN_STORAGE, transfer)
    write_log(operator, "inbound", batch["batch_no"], "")
    return {"batch": batch, "transfer": transfer}


def outbound(batch_id, vehicle_id, location, operator):
    """出库转运：绑定车辆，状态推进到 in_transit。"""
    batch = batch_model.get_batch_by_id(batch_id)
    validate_transfer(batch["status"], BATCH_STATUS_IN_TRANSIT)
    # TODO: 校验 vehicle_id 对应档案存在，否则抛 3007
    transfer = {
        "batch_no": batch["batch_no"],
        "operation_type": TRANSFER_OUTBOUND,
        "location": location,
        "vehicle_id": vehicle_id,
        "operator": operator,
    }
    batch_model.transfer_with_status(batch_id, BATCH_STATUS_IN_TRANSIT, transfer)
    write_log(operator, "outbound", batch["batch_no"], "")
    return {"batch": batch, "transfer": transfer}


def get_batch_detail(batch_id):
    """批次详情与流转记录。"""
    batch = batch_model.get_batch_by_id(batch_id)
    return {"batch": batch, "transfers": batch_model.list_transfers(batch["batch_no"])}


def list_batches(filters, page, page_size):
    """分页查询批次。"""
    return batch_model.list_batches(filters, page, page_size)
