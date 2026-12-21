"""数据字典服务：术语展示与维护，不改变任何业务枚举的判定逻辑。

权限口径：字典查询全员只读，维护（新增/修改/删除）仅管理员；
重复条目（同类型+编码）抛 8001，条目不存在抛 8002，错误码走统一映射。
"""

from common.exception import DictEntryExistsError, DictEntryNotFoundError
from common.validators import require_length, require_one_of
from model import dict_model

# 启用状态白名单
_ENABLED = (0, 1, "0", "1")


def list_dicts(filters, page, page_size):
    """分页查询字典条目，参数由 DTO 校验后透传。"""
    return dict_model.list_dicts(filters, page, page_size)


def list_dicts_total(filters):
    """字典条目总数，供分页控件使用。"""
    return dict_model.list_dicts_total(filters)


def create_dict(data, operator):
    """新增字典条目：校验必填与启用状态，重复（类型+编码）抛 8001。"""
    dict_type = require_length(data.get("dict_type"), "字典类型", min_len=1, max_len=64)
    code = require_length(data.get("code"), "字典编码", min_len=1, max_len=64)
    label = require_length(data.get("label"), "中文名称", min_len=1, max_len=128)
    enabled = require_one_of(data.get("enabled", 1), "启用状态", _ENABLED)
    if dict_model.get_by_type_code(dict_type, code):
        raise DictEntryExistsError()
    values = {
        "dict_type": dict_type,
        "code": code,
        "label": label,
        "description": data.get("description"),
        "sort_order": data.get("sort_order", 0),
        "enabled": int(enabled),
        "remark": data.get("remark"),
        "created_by": operator,
    }
    dict_model.insert_dict(values)
    return values


def update_dict(dict_id, data):
    """修改字典条目：白名单字段更新，条目不存在抛 8002。"""
    fields = {}
    if "label" in data:
        fields["label"] = require_length(data["label"], "中文名称", min_len=1, max_len=128)
    if "description" in data:
        fields["description"] = data["description"]
    if "sort_order" in data:
        fields["sort_order"] = int(data["sort_order"])
    if "enabled" in data:
        fields["enabled"] = int(require_one_of(data["enabled"], "启用状态", _ENABLED))
    if "remark" in data:
        fields["remark"] = data["remark"]
    if not fields:
        return {"id": dict_id, "updated": 0}
    affected = dict_model.update_dict(dict_id, fields)
    if affected == 0:
        raise DictEntryNotFoundError()
    return {"id": dict_id, "updated": affected}


def delete_dict(dict_id):
    """删除字典条目，条目不存在抛 8002。"""
    affected = dict_model.delete_dict(dict_id)
    if affected == 0:
        raise DictEntryNotFoundError()
    return {"id": dict_id, "deleted": affected}
