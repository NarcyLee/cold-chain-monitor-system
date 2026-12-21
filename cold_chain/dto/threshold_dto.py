"""阈值模板与批次阈值覆盖相关 DTO。

1. ``ThresholdTemplateDTO``：品类阈值模板的完整入参校验（新增/修改共用）。
2. ``BatchThresholdDTO``：新建批次时的可选阈值信息（品类、模板主键、四个覆盖值）。
   四个覆盖字段允许缺省，缺省即"不覆盖"，由业务层按三级优先级解析。
"""

from common.validators import (
    optional_number,
    optional_positive_int,
    optional_text,
    require_length,
    require_number,
)
from dto.base import BaseDTO


class ThresholdTemplateDTO(BaseDTO):
    """品类阈值模板：品类必填，温度/湿度两组阈值必填，备注可选。"""

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "category": require_length(
                data.get("category"), "品类", min_len=1, max_len=64
            ),
            "alarm_upper": require_number(data.get("alarm_upper"), "温度告警上限"),
            "hysteresis_lower": require_number(
                data.get("hysteresis_lower"), "温度滞环解除阈值"
            ),
            "humidity_upper": require_number(data.get("humidity_upper"), "湿度告警上限"),
            "humidity_lower": require_number(data.get("humidity_lower"), "湿度滞环解除阈值"),
            "remark": optional_text(data.get("remark"), max_len=255),
        }
        return cls(values)


class BatchThresholdDTO(BaseDTO):
    """新建批次的可选阈值信息：全部字段可缺省，缺失表示交由三级优先级解析。"""

    # 覆盖字段 -> 中文名，供统一校验使用，避免逐字段硬编码
    OVERRIDE_FIELDS = (
        ("override_temp_upper", "覆盖温度告警上限"),
        ("override_temp_lower", "覆盖温度滞环解除阈值"),
        ("override_humidity_upper", "覆盖湿度告警上限"),
        ("override_humidity_lower", "覆盖湿度滞环解除阈值"),
    )

    def __init__(self, values):
        self.values = values

    @classmethod
    def parse(cls, data):
        values = {
            "category": optional_text(data.get("category"), max_len=64),
            "template_id": optional_positive_int(data.get("template_id"), "阈值模板主键"),
        }
        for field, label in cls.OVERRIDE_FIELDS:
            values[field] = optional_number(data.get(field), label)
        return cls(values)
