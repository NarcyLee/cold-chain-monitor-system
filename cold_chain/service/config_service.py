"""系统参数配置服务：参数展示与维护，不接入现有业务判定逻辑。

阈值/滞环/质检规则仍按原实现，本模块仅提供配置项的展示副本与维护入口，
避免改动任何业务规则；重复参数键抛 8001，参数不存在抛 8002。
"""

from common.exception import ConfigKeyExistsError, ConfigNotFoundError
from common.validators import require_length, require_one_of
from model import config_model

# 启用状态与值类型白名单
_ENABLED = (0, 1, "0", "1")
_VALUE_TYPES = ("string", "int", "float", "bool")


def list_configs(filters, page, page_size):
    """分页查询系统参数，参数由 DTO 校验后透传。"""
    return config_model.list_configs(filters, page, page_size)


def list_configs_total(filters):
    """系统参数总数，供分页控件使用。"""
    return config_model.list_configs_total(filters)


def create_config(data, operator):
    """新增系统参数：校验必填与白名单，重复参数键抛 8001。"""
    config_key = require_length(data.get("config_key"), "参数键", min_len=1, max_len=128)
    config_value = require_length(
        data.get("config_value"), "参数值", min_len=1, max_len=255
    )
    config_group = require_length(
        data.get("config_group"), "参数分组", min_len=1, max_len=64
    )
    value_type = require_one_of(data.get("value_type", "string"), "值类型", _VALUE_TYPES)
    enabled = require_one_of(data.get("enabled", 1), "启用状态", _ENABLED)
    if config_model.get_by_key(config_key):
        raise ConfigKeyExistsError()
    values = {
        "config_key": config_key,
        "config_value": config_value,
        "config_group": config_group,
        "description": data.get("description"),
        "value_type": value_type,
        "enabled": int(enabled),
        "remark": data.get("remark"),
        "updated_by": operator,
    }
    config_model.insert_config(values)
    return values


def update_config(config_id, data):
    """修改系统参数：白名单字段更新，参数不存在抛 8002。"""
    fields = {}
    if "config_value" in data:
        fields["config_value"] = require_length(
            data["config_value"], "参数值", min_len=1, max_len=255
        )
    if "description" in data:
        fields["description"] = data["description"]
    if "value_type" in data:
        fields["value_type"] = require_one_of(data["value_type"], "值类型", _VALUE_TYPES)
    if "enabled" in data:
        fields["enabled"] = int(require_one_of(data["enabled"], "启用状态", _ENABLED))
    if "remark" in data:
        fields["remark"] = data["remark"]
    if "updated_by" in data:
        fields["updated_by"] = data["updated_by"]
    if not fields:
        return {"id": config_id, "updated": 0}
    affected = config_model.update_config(config_id, fields)
    if affected == 0:
        raise ConfigNotFoundError()
    return {"id": config_id, "updated": affected}
