"""车辆温湿度调节申请服务：提前申请把车辆调节到目标温湿度带，完成后车辆可用。

- 申请提交：校验车辆属本企业且无调节中申请单、目标区间滞环关系合法，写入 adjusting 单；
- 调节完成：事务更新车辆档案阈值到目标区间并将申请单置 completed，车辆恢复可用；
- 调节中的车辆由 archive_model 的 NOT EXISTS 守卫自动排除在可用空闲车辆与出库绑定之外；
- 全部数据访问经 model 层参数化查询并自动带租户过滤；不改动既有三态、滞环与权限基线。
"""

from common.constants import VEHICLE_ADJUST_ADJUSTING
from common.exception import (
    VehicleAdjustmentExistsError,
    VehicleAdjustmentNotFoundError,
    VehicleBindingError,
)
from dto.vehicle_adjustment_dto import (
    VehicleAdjustmentCreateDTO,
    VehicleAdjustmentQueryDTO,
)
from model import archive_model, vehicle_adjustment_model
from service.archive_service import validate_threshold_group
from service.log_service import write_log


def request_adjustment(data, operator):
    """提交车辆温湿度调节申请：车辆须属本企业且无调节中申请，目标区间满足 L < H。"""
    values = VehicleAdjustmentCreateDTO.from_dict(data).values
    validate_threshold_group(
        values["target_temp_upper"], values["target_temp_lower"], "目标温度"
    )
    validate_threshold_group(
        values["target_humidity_upper"], values["target_humidity_lower"], "目标湿度"
    )
    vehicle = archive_model.get_vehicle_by_id(values["vehicle_id"])
    if not vehicle:
        raise VehicleBindingError()
    if vehicle_adjustment_model.has_adjusting(values["vehicle_id"]):
        raise VehicleAdjustmentExistsError()

    record = dict(values, status=VEHICLE_ADJUST_ADJUSTING, applicant=operator)
    vehicle_adjustment_model.insert_adjustment(record)
    write_log(operator, "request_vehicle_adjustment", values["vehicle_id"], "")
    return {
        "vehicle_id": values["vehicle_id"],
        "status": VEHICLE_ADJUST_ADJUSTING,
        "target_temp_lower": values["target_temp_lower"],
        "target_temp_upper": values["target_temp_upper"],
        "target_humidity_lower": values["target_humidity_lower"],
        "target_humidity_upper": values["target_humidity_upper"],
    }


def complete_adjustment(adjustment_id, operator):
    """完成调节：按目标区间更新车辆档案阈值并置申请单 completed；车辆恢复可用。"""
    record = vehicle_adjustment_model.get_adjustment_by_id(adjustment_id)
    if not record or record["status"] != VEHICLE_ADJUST_ADJUSTING:
        raise VehicleAdjustmentNotFoundError()
    vehicle_fields = {
        "alarm_upper": record["target_temp_upper"],
        "hysteresis_lower": record["target_temp_lower"],
        "humidity_upper": record["target_humidity_upper"],
        "humidity_lower": record["target_humidity_lower"],
    }
    vehicle_adjustment_model.complete_adjustment(
        adjustment_id, record["vehicle_id"], vehicle_fields, operator
    )
    write_log(operator, "complete_vehicle_adjustment", str(adjustment_id), "")
    return {
        "id": adjustment_id,
        "vehicle_id": record["vehicle_id"],
        "status": "completed",
        "completed_by": operator,
        **vehicle_fields,
    }


def list_adjustments(filters, page, page_size):
    """分页查询本企业调节申请单。"""
    status = VehicleAdjustmentQueryDTO.from_dict(filters or {}).values["status"]
    return vehicle_adjustment_model.list_adjustments(status, page, page_size)


def list_adjustments_total(filters):
    """调节申请单总数，供分页。"""
    status = VehicleAdjustmentQueryDTO.from_dict(filters or {}).values["status"]
    return vehicle_adjustment_model.list_adjustments_total(status)
