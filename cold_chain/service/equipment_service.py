"""设备台账服务：档案维护、编号唯一校验、校准到期提醒、采集质量统计。

业务规则集中在本层：编号唯一、更新存在性、校准状态判定。DTO 只校验入参格式，
model 只做 SQL，二者不越界。设备与批次关联通过 current_batch_no 冗余字段，
溯源按批次反查设备，不改动 t_env_data 核心表。
"""

import datetime

from common.exception import EquipmentExistsError, EquipmentNotFoundError
from dto.equipment_dto import EquipmentCreateDTO, EquipmentUpdateDTO
from model import equipment_model
from service.log_service import write_log

# 写入操作日志时使用的操作类型
_LOG_CREATE = "create_equipment"
_LOG_UPDATE = "update_equipment"


def create_equipment(data, operator):
    """新增设备：DTO 校验 + 编号唯一，写库并记录操作日志。"""
    values = EquipmentCreateDTO.from_dict(data).values
    if equipment_model.get_equipment_by_code(values["code"]):
        raise EquipmentExistsError()
    values["created_by"] = operator
    equipment_model.insert_equipment(values)
    write_log(operator, _LOG_CREATE, values["code"], "")
    return values


def update_equipment(equipment_id, fields, operator):
    """修改设备：DTO 校验已提交字段，校验存在性后更新并记录日志。"""
    values = EquipmentUpdateDTO.from_dict(fields).values
    existing = equipment_model.get_equipment_by_id(equipment_id)
    if not existing:
        raise EquipmentNotFoundError()
    if values:
        equipment_model.update_equipment(equipment_id, values)
    write_log(operator, _LOG_UPDATE, existing["code"], "")
    return {"id": equipment_id, "code": existing["code"], "updated": values}


def get_equipment(equipment_id):
    """设备详情；不存在返回 None，由 bp 层按需转 7001。"""
    return equipment_model.get_equipment_by_id(equipment_id)


def list_equipment(filters, page, page_size):
    """分页查询设备台账。"""
    return equipment_model.list_equipment(filters, page, page_size)


def list_equipment_total(filters):
    """设备总数，供分页控件使用。"""
    return equipment_model.list_equipment_total(filters)


def calibration_due(days_ahead=30):
    """校准到期提醒：返回未来 days_ahead 天内到期的在用设备清单。"""
    rows = equipment_model.list_due_for_calibration(days_ahead)
    items = []
    for row in rows:
        due_at = row.get("due_at")
        items.append(
            {
                "id": row["id"],
                "code": row["code"],
                "name": row["name"],
                "last_calibrated_at": row.get("last_calibrated_at"),
                "calibrate_cycle_days": row["calibrate_cycle_days"],
                "due_at": due_at,
                "overdue": bool(
                    due_at
                    and str(due_at)[:19]
                    < datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ),
            }
        )
    return {"days_ahead": days_ahead, "items": items}


def collection_quality(device_type=None):
    """设备采集质量统计：按设备聚合样本数与首末采集时间。"""
    return equipment_model.collection_quality(device_type)


def equipment_by_batch(batch_no):
    """溯源联动：按批次反查关联设备，仅做展示增强。"""
    return equipment_model.list_by_batch(batch_no)
