"""系统参数配置查询 DTO：参数分组/启用状态/关键字入参校验。"""

from common.validators import optional_text
from dto.base import BaseDTO


class ConfigQueryDTO(BaseDTO):
    """参数查询条件：分组、启用状态、关键字均可选。"""

    def __init__(self, config_group, enabled, keyword):
        self.config_group = config_group
        self.enabled = enabled
        self.keyword = keyword

    @classmethod
    def parse(cls, data):
        config_group = optional_text(data.get("config_group"), max_len=64)
        enabled = optional_text(data.get("enabled"), max_len=1)
        if enabled not in (None, "0", "1"):
            from common.exception import ValidationError

            raise ValidationError("启用状态取值非法")
        keyword = optional_text(data.get("keyword"), max_len=128)
        return cls(config_group, enabled, keyword)

    def to_filters(self):
        """转为 model 层可直接消费的筛选字典。"""
        return {
            "config_group": self.config_group,
            "enabled": self.enabled,
            "keyword": self.keyword,
        }
