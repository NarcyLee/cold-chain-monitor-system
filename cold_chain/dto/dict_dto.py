"""数据字典查询 DTO：字典类型/编码/启用状态/关键字入参校验。"""

from common.validators import optional_text
from dto.base import BaseDTO


class DictQueryDTO(BaseDTO):
    """字典查询条件：类型、编码、启用状态、关键字均可选。"""

    def __init__(self, dict_type, code, enabled, keyword):
        self.dict_type = dict_type
        self.code = code
        self.enabled = enabled
        self.keyword = keyword

    @classmethod
    def parse(cls, data):
        dict_type = optional_text(data.get("dict_type"), max_len=64)
        code = optional_text(data.get("code"), max_len=64)
        enabled = optional_text(data.get("enabled"), max_len=1)
        if enabled not in (None, "0", "1"):
            from common.exception import ValidationError

            raise ValidationError("启用状态取值非法")
        keyword = optional_text(data.get("keyword"), max_len=128)
        return cls(dict_type, code, enabled, keyword)

    def to_filters(self):
        """转为 model 层可直接消费的筛选字典。"""
        return {
            "dict_type": self.dict_type,
            "code": self.code,
            "enabled": self.enabled,
            "keyword": self.keyword,
        }
