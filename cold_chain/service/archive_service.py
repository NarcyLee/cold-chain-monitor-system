"""档案服务：冷库/车辆档案维护，阈值大小关系校验（L < H，epsilon 辅助）。"""

from common.constants import EPSILON
from common.exception import (
    ColdStorageExistsError,
    ThresholdConfigError,
    ValidationError,
    VehicleExistsError,
)
from dto.archive_dto import ColdStorageDTO, VehicleDTO
from model import archive_model
from service.log_service import write_log

# 阈值字段对：(上限字段, 滞环解除字段, 指标名)
_THRESHOLD_PAIRS = (
    ("alarm_upper", "hysteresis_lower", "温度"),
    ("humidity_upper", "humidity_lower", "湿度"),
)


def validate_threshold_group(upper, lower, label):
    """校验 L < H；浮点比较以 epsilon 辅助相等边界判断。"""
    if upper is None or lower is None:
        raise ValidationError(f"{label}阈值不能为空")
    if upper - lower <= EPSILON:
        raise ThresholdConfigError(f"{label}滞环解除阈值须小于告警上限")
    return True


def validate_all_thresholds(data):
    """温度组与湿度组分别独立校验，不混用；只校验实际提交的字段组。"""
    for upper_key, lower_key, label in _THRESHOLD_PAIRS:
        if upper_key in data or lower_key in data:
            validate_threshold_group(data.get(upper_key), data.get(lower_key), label)
    return True


def create_cold_storage(data, operator):
    """新增冷库档案：DTO 校验必填与数值，再校验阈值关系与编号唯一。"""
    values = ColdStorageDTO.from_dict(data).values
    validate_all_thresholds(values)
    if archive_model.get_cold_storage_by_code(values["code"]):
        raise ColdStorageExistsError()
    archive_model.insert_cold_storage(values)
    write_log(operator, "create_cold_storage", values["code"], "")
    return values


def update_cold_storage(archive_id, fields, operator):
    """修改冷库档案：提交阈值时仍须满足大小关系。"""
    if any(
        k in fields
        for k in ("alarm_upper", "hysteresis_lower", "humidity_upper", "humidity_lower")
    ):
        validate_all_thresholds(fields)
    archive_model.update_cold_storage(archive_id, fields)
    write_log(operator, "update_cold_storage", f"id={archive_id}", "")
    return fields


def list_cold_storages(filters, page, page_size):
    """冷库档案列表。"""
    return archive_model.list_cold_storages(filters, page, page_size)


def list_cold_storages_total(filters):
    """冷库档案总数，供分页控件使用。"""
    return archive_model.list_cold_storages_total(filters)


def create_vehicle(data, operator):
    """新增冷链车辆档案：DTO 校验必填与数值，再校验阈值关系与车牌唯一。"""
    values = VehicleDTO.from_dict(data).values
    validate_all_thresholds(values)
    if archive_model.get_vehicle_by_plate(values["plate_no"]):
        raise VehicleExistsError()
    archive_model.insert_vehicle(values)
    write_log(operator, "create_vehicle", values["plate_no"], "")
    return values


def update_vehicle(vehicle_id, fields, operator):
    """修改冷链车辆档案：提交阈值时仍须满足大小关系。"""
    if any(
        k in fields
        for k in ("alarm_upper", "hysteresis_lower", "humidity_upper", "humidity_lower")
    ):
        validate_all_thresholds(fields)
    archive_model.update_vehicle(vehicle_id, fields)
    write_log(operator, "update_vehicle", f"id={vehicle_id}", "")
    return fields


def list_vehicles(filters, page, page_size):
    """冷链车辆档案列表。"""
    return archive_model.list_vehicles(filters, page, page_size)


def list_vehicles_total(filters):
    """车辆档案总数，供分页控件使用。"""
    return archive_model.list_vehicles_total(filters)
